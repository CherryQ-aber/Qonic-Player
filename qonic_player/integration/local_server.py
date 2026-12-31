from __future__ import annotations

import logging
from collections.abc import Callable

from PySide6.QtCore import QObject
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from qonic_player.integration.protocol import (
    MAX_MESSAGE_BYTES,
    IpcProtocolError,
    IpcRequest,
    IpcResponse,
)


LOGGER = logging.getLogger("qonic_player.integration.local_server")


class QonicLocalServer(QObject):
    """Newline-delimited JSON server scoped to the current desktop user."""

    def __init__(
        self,
        server_name: str,
        handler: Callable[[IpcRequest], IpcResponse],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._server_name = server_name
        self._handler = handler
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._accept_connections)
        self._buffers: dict[QLocalSocket, bytearray] = {}

    @property
    def is_listening(self) -> bool:
        return self._server.isListening()

    def start(self) -> bool:
        if self._server.isListening():
            return True
        if not self._server.listen(self._server_name):
            LOGGER.warning(
                "Could not start Qonic IPC server %s: %s",
                self._server_name,
                self._server.errorString(),
            )
            return False
        return True

    def close(self) -> None:
        for socket in tuple(self._buffers):
            self._dispose_socket(socket, abort=True)
        self._buffers.clear()
        self._server.close()

    def _accept_connections(self) -> None:
        while self._server.hasPendingConnections():
            socket = self._server.nextPendingConnection()
            if socket is None:
                continue
            self._buffers[socket] = bytearray()
            socket.readyRead.connect(lambda socket=socket: self._read_socket(socket))
            socket.disconnected.connect(lambda socket=socket: self._drop_socket(socket))

    def _read_socket(self, socket: QLocalSocket) -> None:
        buffer = self._buffers.get(socket)
        if buffer is None:
            return
        buffer.extend(bytes(socket.readAll()))
        if len(buffer) > MAX_MESSAGE_BYTES:
            self._write_error(socket, "", "MESSAGE_TOO_LARGE", "IPC message is too large")
            socket.disconnectFromServer()
            return
        while b"\n" in buffer:
            line, _, remainder = buffer.partition(b"\n")
            buffer[:] = remainder
            if not line:
                continue
            try:
                request = IpcRequest.from_bytes(line)
                response = self._handler(request)
            except IpcProtocolError as error:
                self._write_error(socket, "unknown", error.code, str(error))
                continue
            except Exception:
                LOGGER.exception("Unhandled Qonic IPC handler error")
                self._write_error(
                    socket,
                    "unknown",
                    "INTERNAL_ERROR",
                    "The Qonic IPC command could not be completed",
                )
                continue
            socket.write(response.to_bytes())
            socket.flush()

    @staticmethod
    def _write_error(
        socket: QLocalSocket,
        request_id: str,
        code: str,
        message: str,
    ) -> None:
        socket.write(IpcResponse.failure(request_id or "unknown", code, message).to_bytes())
        socket.flush()

    def _drop_socket(self, socket: QLocalSocket) -> None:
        if self._buffers.pop(socket, None) is None:
            return
        self._dispose_socket(socket, abort=False)

    @staticmethod
    def _dispose_socket(socket: QLocalSocket, *, abort: bool) -> None:
        try:
            socket.readyRead.disconnect()
            socket.disconnected.disconnect()
        except (RuntimeError, TypeError):
            pass
        if abort:
            socket.abort()
        socket.deleteLater()
