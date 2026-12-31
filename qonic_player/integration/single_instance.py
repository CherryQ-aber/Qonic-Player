from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import QElapsedTimer, QLockFile, QThread

from qonic_player.integration.client import QonicIpcConnectionError, send_request
from qonic_player.integration.protocol import IpcCommand, IpcRequest, IpcResponse, QONIC_PLAYER_SERVER_NAME


class SingleInstanceGuard:
    """Process-wide current-user ownership independent of named-pipe semantics."""

    def __init__(self, lock_path: str | Path) -> None:
        path = Path(lock_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = QLockFile(str(path))
        self._locked = False

    @property
    def owns_instance(self) -> bool:
        return self._locked

    def try_acquire(self) -> bool:
        if self._locked:
            return True
        self._locked = self._lock.tryLock(0)
        return self._locked

    def release(self) -> None:
        if not self._locked:
            return
        self._lock.unlock()
        self._locked = False


def activate_existing_instance(timeout_ms: int = 2500, *, server_name=QONIC_PLAYER_SERVER_NAME,
                               request: IpcRequest | None = None) -> IpcResponse:
    """Wait boundedly for the lock owner to publish its activation endpoint."""

    request = request or IpcRequest(uuid4().hex, IpcCommand.ACTIVATE_PLAYER)
    timer = QElapsedTimer()
    timer.start()
    last_error = "Qonic Player endpoint is not available"
    while timer.elapsed() < max(250, int(timeout_ms)):
        try:
            response = send_request(request, timeout_ms=400, server_name=server_name)
            if response.request_id != request.request_id:
                raise QonicIpcConnectionError("Unexpected IPC acknowledgement")
            return response
        except QonicIpcConnectionError as error:
            last_error = str(error)
            QThread.msleep(40)
    raise QonicIpcConnectionError(last_error)
