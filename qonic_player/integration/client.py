from __future__ import annotations

from PySide6.QtNetwork import QLocalSocket

from qonic_player.integration.protocol import (
    MAX_MESSAGE_BYTES,
    QONIC_PLAYER_SERVER_NAME,
    IpcRequest,
    IpcResponse,
)


class QonicIpcConnectionError(ConnectionError):
    pass


def send_request(
    request: IpcRequest,
    *,
    server_name: str = QONIC_PLAYER_SERVER_NAME,
    timeout_ms: int = 1500,
) -> IpcResponse:
    """Send one bounded request from a non-GUI peer process."""

    bounded_timeout = max(100, int(timeout_ms))
    socket = QLocalSocket()
    socket.connectToServer(server_name)
    if not socket.waitForConnected(bounded_timeout):
        raise QonicIpcConnectionError(socket.errorString())
    socket.write(request.to_bytes())
    if not socket.waitForBytesWritten(bounded_timeout):
        raise QonicIpcConnectionError(socket.errorString())

    response = bytearray()
    while b"\n" not in response:
        if not socket.waitForReadyRead(bounded_timeout):
            raise QonicIpcConnectionError(socket.errorString() or "IPC response timed out")
        response.extend(bytes(socket.readAll()))
        if len(response) > MAX_MESSAGE_BYTES:
            raise QonicIpcConnectionError("IPC response exceeds the size limit")
    line, _, _ = response.partition(b"\n")
    socket.disconnectFromServer()
    return IpcResponse.from_bytes(line)
