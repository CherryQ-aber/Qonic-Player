"""Explorer requests use the normal per-profile IPC endpoint and UI consent."""
from collections import deque
from pathlib import Path
from uuid import uuid4
import os
import re
import stat

from PySide6.QtCore import QObject, QTimer, QUrl

from qonic_player.updates import UpdateError
from .protocol import IpcCommand, IpcRequest

AUDIO = {".aac", ".flac", ".m4a", ".mp3", ".ogg", ".opus", ".wav"}
INVALID = "请选择本机有效的扩展包或受支持的音频文件。"


def intent(args, home):
    if not args or args == ["--recovery"]:
        return None
    if args == ["--request-exit"]:
        payload = {"action": "exit-prompt", "path": str(home)}
    elif len(args) == 2 and args[0] in ("--open-audio", "--open-extension"):
        payload = {"action": args[0][7:], "path": args[1]}
    else:
        raise UpdateError(INVALID)
    return IpcRequest(uuid4().hex, IpcCommand.DESKTOP_REQUEST, payload)


def checked_path(action, raw):
    if (not isinstance(raw, str) or len(raw) > 32000 or not re.match(r"^[A-Za-z]:[\\/]", raw)
            or ":" in raw[2:] or any(ord(c) < 32 or c in '<>"|*?' for c in raw)
            or any(part.endswith((".", " ")) or os.path.isreserved(part)
                   for part in re.split(r"[\\/]", raw[3:]))):
        raise ValueError(INVALID)
    path = Path(raw)
    if (action == "extension" and path.suffix.lower() == ".qonicext"
            or action == "audio" and path.suffix.lower() in AUDIO):
        for component in reversed((path, *path.parents)):
            if component.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError(INVALID)
        if path.is_file() and path.resolve(strict=True) == path:
            return path
    raise ValueError(INVALID)


class DesktopInbox(QObject):
    """Queue only a bounded, explicit intent. Retry of the same IPC request is idempotent."""

    def __init__(self, app, home, handler, desktop, extensions, updates, blocker, save, window):
        super().__init__(app)
        self.app, self.home, self.handler = app, home, handler
        self.desktop, self.extensions, self.updates = desktop, extensions, updates
        self.blocker, self.save, self.window = blocker, save, window
        self.recent = deque(maxlen=64)
        self.pending = deque()
        self.timer = QTimer(self, interval=100)
        self.timer.timeout.connect(self.dispatch)
        window.desktopExitApproved.connect(self.confirm_exit)

    def receive(self, request):
        data = request.payload
        if (set(data) != {"action", "path"} or data["action"] not in ("exit-prompt", "extension", "audio")
                or not isinstance(data["path"], str) or len(data["path"]) > 32000
                or not re.fullmatch("[a-f0-9]{32}", request.request_id)):
            return False
        if request.request_id in self.recent:
            return True
        if len(self.pending) >= 8 or (data["action"] == "exit-prompt" and data["path"] != str(self.home)):
            return False
        self.recent.append(request.request_id)
        self.pending.append((data["action"], data["path"]))
        self.desktop.activateWindow(self.window)
        if not self.timer.isActive():
            self.timer.start()
        return True

    def explain(self, message):
        self.window.desktopFileNotice(message)

    def blocked(self):
        return (self.blocker() or ("正在处理软件更新，请稍后再试。" if self.updates.view["busy"] else "")
                or ("请先完成扩展安装确认。" if self.extensions.packageReview else ""))

    def confirm_exit(self):
        if reason := self.blocked():
            self.explain(reason)
            return
        try:
            self.save()
        except Exception:
            self.explain("无法保存使用进度，请稍后手动退出。")
            return
        self.app.quit()

    def dispatch(self):
        if not self.pending:
            self.timer.stop()
            return
        if self.window.property("startupActive") or self.extensions.operation == "restore":
            return
        action, raw = self.pending.popleft()
        if action == "exit-prompt":
            reason = self.blocked()
            if reason:
                self.explain(reason)
            else:
                self.window.askDesktopExit()
            return
        try:
            path = checked_path(action, raw)
        except (OSError, ValueError, UnicodeError):
            self.explain(INVALID)
            return
        if action == "extension":
            if self.extensions.packageReview or self.extensions.busy or self.extensions.sceneEditing:
                self.explain("请完成当前扩展操作后再打开安装包。")
                return
            # The package manager owns verification, consent, cancellation, installation and enablement.
            self.window.openDesktopPackage(QUrl.fromLocalFile(str(path)))
        else:
            response = self.handler.handle(IpcRequest(uuid4().hex, IpcCommand.PLAY_IN_QONIC_PLAYER,
                                                       {"path": str(path)}))
            if not response.ok:
                self.explain("无法打开该音频文件，请检查文件格式和访问权限。")
