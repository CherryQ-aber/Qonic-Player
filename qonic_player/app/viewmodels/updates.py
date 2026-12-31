"""User-controlled updates. Qt and settings stay on the GUI thread, I/O stays off it."""
from __future__ import annotations

from datetime import datetime
from queue import Empty, SimpleQueue
from threading import Event, Thread
import time

from PySide6.QtCore import QObject, Property, QSettings, QTimer, Signal, Slot

from qonic_extension_api import _host as host
from qonic_player.updates import Interrupted, UpdateError, trust


DAY = 24 * 3600
UNCONFIGURED = "更新来源尚未配置"
STATES = {
    "idle": "可以手动检查更新", "checking": "正在检查更新…", "current": "已是最新版本",
    "ahead": "当前版本高于已发布版本", "offer": "发现新版本", "downloading": "正在下载更新",
    "paused": "下载已暂停", "verifying": "正在校验更新文件…", "unpacking": "正在解压并核对程序文件…",
    "preparing": "正在准备更新助手…", "ready": "已验证，可以重启并更新",
    "starting": "正在等待更新助手就绪…", "stopping": "正在保存进度…", "cancel": "正在取消更新…",
    "skipped": "已跳过此版本，手动检查仍可查看", "later": "稍后提醒，播放器将继续运行",
    "cancelled": "已取消下载", "saved": "已找到上次下载，可以继续",
}


def blocked_task(video, library, rhythm, extensions, catalog):
    if video and video.job:
        return "正在导出视频，请等待录制结束。"
    if library.isScanning:
        return "正在扫描音乐库，请等待扫描结束。"
    if getattr(library, "folder_job_active", False):
        return "正在处理文件夹歌单，请等任务完成后再试。"
    if library.playlistDrafts:
        return "歌单排序尚未保存，请先保存或放弃更改。"
    if rhythm.update_busy:
        return "正在分析或导出节奏，请等任务完成后再试。"
    if extensions.busy or extensions.scenePending or extensions.sceneEditing:
        return "扩展正在处理任务，请完成后再试。"
    if catalog:
        platform = catalog.musicSources.platform
        if platform and getattr(getattr(platform, "edits", None), "writing", False):
            return "音乐源正在保存更改，请稍后再试。"
    return ""


class UpdateViewModel(QObject):
    changed = Signal()

    def __init__(self, store, client, blocked, save, quit_app, parent=None):
        super().__init__(parent)
        self.store, self.client = store, client
        self._blocked, self._save, self._quit = blocked, save, quit_app
        self._auto = self._get("enabled", "true").lower() != "false"
        self._job = ""
        self._raw, self._release = None, None
        self._state, self._text = "idle", "" if client else UNCONFIGURED
        self._badge = self._error = self._closing = self._cancel = False
        self._received = self._speed = self._unpacked = 0
        self._queue = SimpleQueue()
        self._stop = Event()
        self._thread = None
        self._timer = QTimer(self, interval=90)
        self._timer.timeout.connect(self._drain)
        self._automatic = QTimer(self, singleShot=True)
        self._automatic.timeout.connect(self.automatic)

    def _get(self, key, default=""):
        return str(self.store.value("desktopUpdates/" + key, default))

    def _timestamp(self, key):
        try:
            return max(0, min(32503680000, int(self._get(key, 0))))
        except ValueError:
            return 0

    def _put(self, **settings):
        for key, value in settings.items():
            self.store.setValue("desktopUpdates/" + key, value)
        self.store.sync()
        return self.store.status() == QSettings.Status.NoError

    def _set(self, state, text="", error=False):
        self._state, self._text, self._error = state, text, error
        self.changed.emit()

    @Property("QVariantMap", notify=changed)
    def view(self):
        last = self._timestamp("lastSuccess")
        offer = self._release or {}
        size = offer.get("package", {}).get("size", 0)
        return dict(
            product=host.PRODUCT, platform=host.PLATFORM.title() + " · " + host.ARCHITECTURE,
            channel=("稳定版" if trust.SOURCE else "发行候选") if host.CHANNEL == "stable" else "预览版",
            enabled=self._auto, configured=bool(self.client), status=self._text or STATES.get(self._state, ""),
            checked=datetime.fromtimestamp(last).strftime("%Y-%m-%d %H:%M") if last else "尚未检查",
            state=self._state, busy=bool(self._job), error=self._error, badge=self._badge,
            version=offer.get("version", ""), date=offer.get("publishedAt", "")[:10],
            notes=offer.get("releaseNotes", []), size=float(size), received=float(self._received),
            speed=float(self._speed), progress=(self._unpacked if self._state == "unpacking"
                                              else self._received / size if size else 0.0),
        )

    def start(self, result=""):
        if result:
            self._set("idle", result)
        if self.client:
            self._automatic.start(30000)
            QTimer.singleShot(1500, self._resume)

    def _resume(self):
        if not self._job and self._state == "idle" and not self._closing:
            self._run("saved", self.client.saved)

    @Slot(bool)
    def setAutomatic(self, value):
        self._auto = value
        if not self._put(enabled=value):
            self._set(self._state, "无法保存更新偏好，请检查个人目录权限。", True)
        elif self._auto and self.client:
            self._automatic.start(30000)
        else:
            self._automatic.stop()
        self.changed.emit()

    def automatic(self):
        if not self.client or not self._auto or self._closing:
            return
        now = int(time.time())
        elapsed = now - self._timestamp("lastAttempt")
        if elapsed < DAY:
            self._automatic.start(min(DAY, DAY - elapsed) * 1000 + 1000)
            return
        if self._release and self._state == "ready" and not self._muted(self._release["version"]):
            self._badge = True
            self.changed.emit()
        if self._job or self._release or self._blocked():
            self._automatic.start(60000)
            return
        self._check(True)

    @Slot()
    def check(self):
        self._check(False)

    def _check(self, automatic):
        if self._job or self._closing:
            return
        if not self.client:
            self._set("idle", UNCONFIGURED + "，无需联网即可使用播放器。")
            return
        if not self._put(lastAttempt=int(time.time())) and automatic:
            self._automatic.start(DAY * 1000)
            return
        if self._auto:
            self._automatic.start(DAY * 1000)
        self._run("auto" if automatic else "check", self.client.check, "checking")

    @Slot()
    def skip(self):
        if not self._job and self._release and self._state == "offer":
            self._put(skip=self._release["version"])
            self._dismiss("skipped")

    @Slot()
    def later(self):
        if not self._job and self._release:
            self._put(skip="", deferVersion=self._release["version"], deferUntil=int(time.time()) + DAY)
            if self._state == "offer":
                self._dismiss("later")
            else:
                self._badge = False
                self.changed.emit()

    def _dismiss(self, state):
        self._badge = False
        self._raw = self._release = None
        self._received = self._speed = self._unpacked = 0
        self._set(state)

    def _muted(self, version):
        return (self._get("skip") == version or
                self._get("deferVersion") == version and self._timestamp("deferUntil") > time.time())

    @Slot()
    def download(self):
        if self._job or not self._release or self._state not in ("offer", "paused", "saved", "retry"):
            return
        raw = self._raw
        last = [0.0]

        def notify(state, done, extra):
            now = time.monotonic()
            if state != "unpacking" or now - last[0] > .15:
                last[0] = now
                self._queue.put(("progress", (state, done, extra)))

        self._put(skip="", deferVersion="")
        self._badge = True
        self._run("download", lambda: self.client.prepare(raw, self._poll, notify), "downloading")

    @Slot()
    def pause(self):
        if self._job == "download" and self._state == "downloading":
            self._stop.set()
            self._set("stopping")

    @Slot()
    def cancel(self):
        if self._job == "download":
            self._cancel = True
            self._stop.set()
            self._set("cancel")
        elif not self._job and self._release:
            self._run("cancel", self.client.cancel, "cancel")

    @Slot()
    def restart(self):
        if not self._job and self._state == "ready":
            blocked = self._blocked()
            if blocked:
                self._set("ready", blocked, True)
            else:
                self._run("restart", lambda: self.client.restart(self._poll), "starting")

    def _poll(self):
        if self._stop.is_set():
            raise Interrupted

    def _run(self, job, work, state=""):
        if self._closing or self._job:
            return
        self._stop.clear()
        self._cancel = False
        self._job = job
        self._previous = self._state
        if state:
            self._set(state)
        else:
            self.changed.emit()
        self._timer.start()

        def run():
            try:
                result = ("ok", work())
            except Interrupted:
                result = ("pause", None)
            except UpdateError as error:
                result = ("error", str(error))
            except PermissionError:
                result = ("error", "无法写入更新目录，请检查文件占用及目录权限。")
            except OSError:
                result = ("error", "无法读写更新文件，请检查磁盘空间、目录权限和文件占用。")
            except Exception:
                result = ("error", "更新未完成，请稍后重试。")
            self._queue.put(result)

        self._thread = Thread(target=run, name="QonicUpdate", daemon=True)
        self._thread.start()

    def _drain(self):
        while not self._closing:
            try:
                event, data = self._queue.get_nowait()
            except Empty:
                return
            if event == "progress":
                state, value, rate = data
                # A pause can race the last UI sample. Keep the final flushed byte count
                # without changing back from "stopping" to "downloading".
                if self._stop.is_set():
                    if state == "downloading":
                        self._received = value
                else:
                    if state == "unpacking":
                        self._unpacked = value / rate
                    else:
                        self._received, self._speed = value, rate
                    self._set(state)
                continue
            self._timer.stop()
            job, self._job = self._job, ""
            self._speed = 0
            if self._cancel:
                self.cancel()
            elif event == "error":
                self._put(lastProblem=data)
                state = ("ready" if job == "restart" else self._previous if job in ("check", "auto")
                         else "retry" if self._release else "idle")
                self._set("conflict" if self._previous == "conflict" else state, data, True)
            elif event == "pause":
                self._set("paused")
            elif job in ("check", "auto"):
                self._checked(job == "auto", *data)
            elif job == "saved":
                if data:
                    self._raw, self._release, self._received = data
                    if self._get("conflictVersion") == self._release["version"] or self._changed(self._release):
                        self._conflict(self._release["version"])
                    else:
                        self._badge = not self._muted(self._release["version"])
                        self._set("saved")
                else:
                    self.changed.emit()
            elif job == "cancel":
                self._dismiss("cancelled")
            elif job == "download":
                self._received = data["package"]["size"]
                self._set("ready")
            elif job == "restart":
                self._approve(data)
            return

    def _changed(self, release):
        package = release["package"]
        return (self._get("version") == release["version"]
                and (self._get("archive") not in ("", package["sha256"])
                     or self._get("inventory") not in ("", package["filesSha256"])
                     or self._get("build") not in ("", release["build"])))

    def _conflict(self, version):
        # Don't leave an old download/restart action enabled after a conflicting signed response.
        problem = "相同版本的更新包发生变化，已停止更新。请重新检查发行信息。"
        self._put(conflictVersion=version, lastProblem=problem)
        self._badge = False
        self._set("conflict", problem, True)

    def _checked(self, automatic, comparison, raw, release):
        version, package = release["version"], release["package"]
        if self._changed(release):
            self._conflict(version)
            return
        self._put(lastSuccess=int(time.time()), lastProblem="", version=version, archive=package["sha256"],
                  inventory=package["filesSha256"], build=release["build"], conflictVersion="")
        if comparison <= 0:
            self._dismiss("current" if comparison == 0 else "ahead")
        elif automatic and self._muted(version):
            self._dismiss("skipped" if self._get("skip") == version else "later")
        else:
            self._badge = not self._muted(version)
            same = self._release and self._release["package"] == package
            if not same:
                self._received = self._unpacked = 0
            self._raw, self._release = raw, release
            self._set(self._previous if same and self._previous in ("paused", "saved", "ready") else "offer")

    def _approve(self, token):
        from qonic_player.updates.transaction import decide

        reason = self._blocked()
        if not reason:
            try:
                self._save()
            except Exception:
                reason = "播放状态或设置未能保存，已取消重启。"
        try:
            decide(self.client.paths, token, not reason, self._release)
        except UpdateError as exc:
            reason = str(exc)
        except OSError:
            reason = "无法确认安装，已取消重启。"
        if reason:
            self._set("ready", reason, True)
        else:
            self._quit()

    def close(self):
        self._closing = True
        self._automatic.stop()
        self._timer.stop()
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(.35)
