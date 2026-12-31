from __future__ import annotations

import logging
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot
from PySide6.QtNetwork import QLocalSocket

from qonic_player.integration.command_handler import QonicIntegrationCommandHandler
from qonic_player.integration.local_server import QonicLocalServer
from qonic_player.integration.protocol import (
    MAX_MESSAGE_BYTES,
    QONIC_AUDIO_SERVER_NAME,
    QONIC_PLAYER_SERVER_NAME,
    IpcCommand,
    IpcRequest,
    IpcResponse,
)


LOGGER = logging.getLogger("qonic_player.integration.viewmodel")


class QonicEcosystemViewModel(QObject):
    """Qt adapter for inbound Player IPC and outbound Qonic Audio handoff."""

    feedbackChanged = Signal()
    availabilityChanged = Signal()

    def __init__(
        self,
        command_handler: QonicIntegrationCommandHandler,
        parent: QObject | None = None,
        *,
        player_server_name: str = QONIC_PLAYER_SERVER_NAME,
        audio_server_name: str = QONIC_AUDIO_SERVER_NAME,
        request_timeout_ms: int = 1200,
    ) -> None:
        super().__init__(parent)
        self._server = QonicLocalServer(player_server_name, command_handler.handle, self)
        self._audio_server_name = audio_server_name
        self._request_timeout_ms = max(100, int(request_timeout_ms))
        self._feedback = ""
        self._socket: QLocalSocket | None = None
        self._request_id = ""
        self._response_buffer = bytearray()
        self._request_timer = QTimer(self)
        self._request_timer.setSingleShot(True)
        self._request_timer.timeout.connect(self._on_request_timeout)

    @Property(str, notify=feedbackChanged)
    def feedback(self) -> str:
        return self._feedback

    @Property(bool, notify=availabilityChanged)
    def playerIpcAvailable(self) -> bool:  # noqa: N802
        return self._server.is_listening

    @Property(bool, notify=availabilityChanged)
    def qonicAudioRequestPending(self) -> bool:  # noqa: N802
        return self._socket is not None

    def start(self) -> bool:
        started = self._server.start()
        self.availabilityChanged.emit()
        return started

    @Slot(str, result=bool)
    def openInQonicAudio(self, raw_path: str) -> bool:  # noqa: N802
        if self._socket is not None:
            self._set_feedback("正在等待 Qonic Audio 响应")
            return False
        path = Path(raw_path).expanduser().resolve(strict=False)
        if not path.is_file():
            self._set_feedback("无法在 Qonic Audio 中打开：源文件不存在")
            return False

        self._request_id = uuid4().hex
        request = IpcRequest(
            self._request_id,
            IpcCommand.OPEN_IN_QONIC_AUDIO,
            {"path": str(path)},
        )
        socket = QLocalSocket(self)
        self._socket = socket
        self._response_buffer.clear()
        socket.connected.connect(lambda: self._send_request(request))
        socket.readyRead.connect(self._read_response)
        socket.errorOccurred.connect(self._on_socket_error)
        socket.connectToServer(self._audio_server_name)
        self._request_timer.start(self._request_timeout_ms)
        self.availabilityChanged.emit()
        return True

    @Slot()
    def clearFeedback(self) -> None:  # noqa: N802
        self._set_feedback("")

    def close(self) -> None:
        self._request_timer.stop()
        self._finish_request()
        self._server.close()
        self.availabilityChanged.emit()

    def _send_request(self, request: IpcRequest) -> None:
        if self._socket is None:
            return
        self._socket.write(request.to_bytes())
        self._socket.flush()

    def _read_response(self) -> None:
        socket = self._socket
        if socket is None:
            return
        self._response_buffer.extend(bytes(socket.readAll()))
        if len(self._response_buffer) > MAX_MESSAGE_BYTES:
            self._set_feedback("Qonic Audio 返回了无效的超大响应")
            self._finish_request()
            return
        if b"\n" not in self._response_buffer:
            return
        line, _, _ = self._response_buffer.partition(b"\n")
        try:
            response = IpcResponse.from_bytes(line)
        except ValueError:
            LOGGER.warning("Could not decode Qonic Audio IPC response", exc_info=True)
            self._set_feedback("Qonic Audio 返回了无法识别的响应")
        else:
            if response.request_id != self._request_id:
                self._set_feedback("Qonic Audio 返回了不匹配的请求确认")
            elif response.ok:
                self._set_feedback("已发送到 Qonic Audio")
            else:
                self._set_feedback(f"Qonic Audio 未能打开文件：{response.error_message}")
        self._finish_request()

    def _on_socket_error(self, _error: QLocalSocket.LocalSocketError) -> None:
        if self._socket is None:
            return
        self._set_feedback("Qonic Audio 尚未提供兼容的本地集成入口")
        self._finish_request()

    def _on_request_timeout(self) -> None:
        if self._socket is None:
            return
        self._set_feedback("等待 Qonic Audio 响应超时")
        self._finish_request()

    def _finish_request(self) -> None:
        socket = self._socket
        self._socket = None
        self._request_id = ""
        self._response_buffer.clear()
        self._request_timer.stop()
        if socket is not None:
            try:
                socket.connected.disconnect()
                socket.readyRead.disconnect()
                socket.errorOccurred.disconnect()
            except RuntimeError:
                pass
            socket.abort()
            socket.deleteLater()
        self.availabilityChanged.emit()

    def _set_feedback(self, feedback: str) -> None:
        if feedback == self._feedback:
            # A repeated handoff result refreshes the one Shell notification
            # instead of leaving its previous timeout running.
            if feedback:
                self.feedbackChanged.emit()
            return
        self._feedback = feedback
        self.feedbackChanged.emit()
