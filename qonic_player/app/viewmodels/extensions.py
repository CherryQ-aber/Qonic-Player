"""A lazy Qt projection. One short-lived operation at a time, no playback callbacks."""
from __future__ import annotations

import logging
from pathlib import Path
import stat
from threading import Thread

from PySide6.QtCore import QObject, Property, Qt, QTimer, QUrl, Signal, Slot

LOGGER = logging.getLogger("qonic_player.extensions")


class ExtensionModel(QObject):
    menusChanged = Signal()
    unreadChanged = Signal()
    reminder = Signal(bool)
    managementChanged = Signal()
    busyChanged = Signal()
    feedback = Signal(str)
    declined = Signal(str)
    sceneRequested = Signal(int)
    sceneReady = Signal(int)
    sceneChanged = Signal()
    sceneEditingChanged = Signal()
    _completed = Signal(object)
    _activityChanged = Signal()
    noticeChanged = Signal()
    observingChanged = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self._config = self._host = self._worker = self._watch = None
        self._closer = None
        self._music = None
        self._failed_sources = []
        self._disposed = self._timed_out = self._visible = self._pending_refresh = False
        self._menus, self._rows = [], []
        self._review, self._archives = {}, []
        self._recovery = False
        self._visit = 0
        self._unread = self._problem = self._operation = ""
        self._revision = self._inviting = self._latest = self._interaction = 0
        self._view = self._release = self._change = None
        self._queue = []
        self._finishing = False
        self._player = self._activity = None
        self._wake = False
        self._notice = {}
        self._notice_actions = []
        self._activityChanged.connect(self._activity_ready, Qt.QueuedConnection)
        self._completed.connect(self._finish, Qt.QueuedConnection)

    def bind_music(self, registry):
        self._music = registry

    def bind_player(self, controller, backend, library, settings, window):
        """Keep application references on this side of the adapter only."""
        from uuid import uuid4
        self._player = (controller, backend, library, settings, window)
        self._scope = uuid4().hex

    @Property(bool, notify=observingChanged)
    def observing(self):
        return bool(self._activity and self._activity.feeds)

    @Slot(str)
    def visualPresented(self, scene):
        if self._activity:
            self._activity.visible(scene)

    def _port(self):
        if not self._player:
            return None
        from qonic_player.extension_host.activity import ActivityPort
        repository = self._player[2]._service.repository

        def inventory(progress, cancelled):
            from qonic_player.library.activity import snapshot
            return snapshot(repository, progress, cancelled)

        return ActivityPort(self._scope, self._activityChanged.emit, inventory)

    @Slot()
    def _activity_ready(self):
        if not self._disposed and not self._timed_out:
            self._wake = True
            self._next()

    @Property("QVariantMap", notify=noticeChanged)
    def notice(self):
        return self._notice

    @Slot(str, str)
    def respondNotice(self, token, verb):
        if (self._disposed or self._timed_out or not token or self._notice.get("token") != token
                or verb not in ("open", "dismiss", "displayed")):
            return
        if (token, verb) not in self._notice_actions:
            self._notice_actions.append((token, verb))
        self._next()

    def _bind_feeds(self, result):
        feeds = result.get("feeds", ())
        if feeds and self._player and not self._activity:
            from qonic_player.app.viewmodels.extension_activity import PlayerActivity
            self._activity = PlayerActivity(self, *self._player)
        if self._activity:
            self._activity.update(feeds)
            if not feeds and not result.get("card"):
                self._activity.close()
                self._activity = None
        notice = result.get("banner", {})
        if self._notice != notice:
            self._notice = notice
            self.noticeChanged.emit()

    def _stop_feeds(self):
        if self._activity:
            self._activity.close()
            self._activity = None
        self._notice_actions.clear()
        self._wake = False
        if self._notice:
            self._notice = {}
            self.noticeChanged.emit()

    def configure(self, root: Path, **options):
        """Only the application composition root (or isolated harness) supplies a profile."""
        if self._config is not None:
            raise RuntimeError("Extension model already configured")
        self._config = (root, options)

    def start(self):
        # One existence check. No host implementation, catalog, thread or timer on a clean start.
        if not self._config:
            return
        try:
            info = (self._config[0] / "extension-packages").lstat()
        except FileNotFoundError:
            return
        except OSError:
            self._problem = "无法检查扩展目录，请在扩展管理中重试"
            return
        if stat.S_ISDIR(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 0x400:
            self._start("restore")

    @Property("QVariantList", notify=menusChanged)
    def menus(self):
        return self._menus

    @Property(str, notify=unreadChanged)
    def unread(self):
        return self._unread

    @Property("QVariantList", notify=managementChanged)
    def rows(self):
        return self._rows

    @Property(bool, notify=managementChanged)
    def recoveryMode(self):
        return self._recovery

    @Property("QVariantMap", notify=managementChanged)
    def packageReview(self):
        return self._review

    @Property("QVariantList", notify=managementChanged)
    def retainedArchives(self):
        return self._archives

    @Property(str, notify=managementChanged)
    def problem(self):
        return self._problem

    @Property(str, notify=busyChanged)
    def operation(self):
        return self._operation

    @Property(bool, notify=busyChanged)
    def busy(self):
        return self._worker is not None or self._timed_out

    @Property(int, notify=busyChanged)
    def commandRevision(self):
        return self._revision

    @Property(bool, notify=sceneChanged)
    def scenePending(self):
        return bool(self._inviting or self._view and not self._view.live)

    @Property(bool, notify=sceneChanged)
    def sceneActive(self):
        return bool(self._view and self._view.live)

    @Property(bool, notify=sceneChanged)
    def sceneIntegrated(self):
        return bool(self.sceneActive and self._view.parts)

    @Property(bool, notify=sceneEditingChanged)
    def sceneEditing(self):
        return bool(self.sceneActive and self._view.attached() and self._view.item.property("editing"))

    @Slot(bool)
    def manage(self, visible):
        if self._disposed or self._visible == visible:
            return
        self._visible = visible
        self._visit += 1
        if not visible:
            self._review, self._archives = {}, []
            if self._host and not self.busy:
                self._host.files.cancel()
            self._pending_refresh = False
            self._rows = []
            self.managementChanged.emit()
        elif self.busy:
            self._pending_refresh = True
        else:
            self._start("refresh")

    @Slot(QUrl)
    def inspectPackage(self, url):
        if (not self._visible or self._disposed or self.busy or self._review or self._view or self._inviting):
            return
        if not url.isLocalFile() or url.host() or url.hasQuery() or url.hasFragment():
            self._problem = "请选择本机的 .qonicext 文件"
            self.managementChanged.emit()
            return
        self._problem = ""
        self.managementChanged.emit()
        self._start("inspectPackage", payload=(self._visit, Path(url.toLocalFile())))

    @Slot(bool)
    def confirmPackage(self, accepted):
        view = self._review
        if (self._visible and not self.busy and view and not view["complete"] and not view["problem"]
                and (not view["confirm"] or accepted) and not self._view and not self._inviting):
            self._start("installPackage", view["id"], (self._visit, view["token"], accepted))

    @Slot(bool)
    def dismissPackage(self, enable):
        if not self._visible or not self._review or self.busy:
            return
        view, self._review = self._review, {}
        self._host.files.cancel()
        self.managementChanged.emit()
        if enable and view["complete"] and view["canEnable"]:
            self.operate(view["id"], "enable")

    @Slot(str, bool)
    def clearArchive(self, owner, confirmed):
        if (self._visible and not self.busy and confirmed and not self._review
                and (owner in self._archives or any(r["id"] == owner and r.get("canClear") for r in self._rows))):
            self._start("clearArchive", owner, confirmed)

    @Slot(str, str)
    def operate(self, owner, verb):
        if self._visible and not self._review and verb in ("install", "uninstall", "enable", "disable"):
            if verb != "enable" and (self._inviting or self._view):
                self._change = (verb, owner)
                self.leaveScene()
                return
            self._start(verb, owner)

    @Slot(str)
    def openBackups(self, owner):
        """A host settings action. Scenes cannot choose or receive a filesystem path."""
        if (not self._visible or self._view or self._disposed or self.busy or not self._host
                or not any(row["id"] == owner and row.get("hasBackups") for row in self._rows)):
            return
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from qonic_player.extension_host.state import available_backups
        folder = available_backups(self._host.root, owner, self._host.profile)
        if not folder or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            self.declined.emit("未能打开本机备份文件夹，请检查目录和访问权限。")

    @Slot(str, result=bool)
    @Slot(str, int, result=bool)
    def invoke(self, route, revision=None):
        if self._disposed:
            return False
        if self.busy or self._view or self._finishing:
            self.declined.emit("扩展正在处理请求，请稍后再试")
            return False
        if revision is not None and (revision != self._revision or not any(
                row["route"] == route and row["enabled"] for row in self._menus)):
            self.declined.emit("扩展入口已变化，请重新选择")
            return False
        return self._start("invoke", route)

    @Slot(int, QObject)
    @Slot(int, QObject, QObject, QObject)
    def assembleScene(self, request, mount, backdrop=None, header=None):
        if self._awaiting(request):
            try:
                self._view.load(mount, backdrop, header)
            except Exception:
                self.rejectScene(request)

    def _awaiting(self, request):
        return self._view and not self._view.live and self._view.ticket.request == request

    @Slot(int)
    def acceptScene(self, request):
        if self._awaiting(request) and self._view.item is not None and self._view.show():
            self.sceneChanged.emit()
            self.sceneEditingChanged.emit()

    @Slot(int)
    def rejectScene(self, request):
        if self._awaiting(request):
            self.leaveScene()
            self.declined.emit("扩展页面无法打开，已保留原页面")

    @Slot(bool, bool, bool)
    def updateScene(self, active, playing, reduced):
        if self._view:
            self._view.bridge.update(active and self.sceneActive, playing, reduced)

    @Slot()
    def escapeScene(self):
        if self.sceneActive and self._view.attached():
            try:
                escape = getattr(self._view.item, "backStep", None)
                if escape and escape():
                    return
            except RuntimeError:
                pass
        self.leaveScene()

    def _detach(self):
        self._inviting = 0
        self._queue.clear()
        if self._view:
            if self._activity:
                self._activity.resolve(None, False)
            view, self._view = self._view, None
            self._release = view.ticket
            view.release()
        self.sceneChanged.emit()
        self.sceneEditingChanged.emit()

    @Slot()
    def leaveScene(self):
        if self._inviting or self._view:
            self._detach()
            self._next()

    def send_scene(self, view, action, data, presented):
        from qonic_player.extension_host.scenes import check_message

        if (self._disposed or view is not self._view or action == "refresh"
                or (action in view.presented) != presented):
            return False
        try:
            check_message(action, data)
        except ValueError:
            return False
        # A transactional command is a barrier. Only coalesce adjacent replaceable
        # queries and discard earlier replies even when they were already running.
        if action in view.replaceable and self._queue and self._queue[-1][2] in view.replaceable:
            self._queue.pop()
        if len(self._queue) >= 12 or (presented and (self.busy or self._queue)):
            return False
        self._latest += 1
        if not presented:
            # Invalidate outstanding user actions immediately, including a pending
            # local lookup. Frame acknowledgements do not change the selection.
            self._interaction = self._latest
        self._queue.append((view.ticket, self._latest, action, data, presented))
        view.bridge.set_pending(True)
        self._next()
        return True

    def _next(self):
        if self._disposed or self.busy or self._finishing:
            return
        if self._release:
            ticket, self._release = self._release, None
            self._start("release", payload=ticket)
        elif self._failed_sources:
            self._start("sourceFailed", self._failed_sources.pop(0))
        elif self._change:
            change, self._change = self._change, None
            self._start(*change)
        elif self._pending_refresh:
            self._pending_refresh = False
            self._start("refresh")
        elif self._queue:
            self._start("scene", payload=self._queue.pop(0))
        elif self._notice_actions:
            token, verb = self._notice_actions.pop(0)
            if token == self._notice.get("token"):
                self._start("notice" if verb == "open" and not self._view else "notice_ack", token, verb)
            else:
                self._next()
        elif self._wake:
            self._wake = False
            self._start("activity")
        else:
            if self._view:
                self._view.bridge.set_pending(False)
            self.busyChanged.emit()

    def simulate(self, topic: str, **payload):
        """Python test harness only. Deliberately not a QML slot."""
        self._start("simulate", topic, payload)

    def _start(self, verb, key="", payload=None):
        if self._disposed or self.busy:
            return False
        if self._config is None:
            self._problem = "当前隔离会话未配置扩展目录"
            self.managementChanged.emit()
            return False
        if self._activity and verb in ("disable", "install", "installPackage", "uninstall", "scene", "invoke"):
            self._activity.transport.flush()
        self._revision += 1
        self._operation = verb
        self._watch = QTimer(self, singleShot=True, interval=8000)
        self._watch.timeout.connect(self._expired)
        self._watch.start()
        try:
            self._worker = Thread(target=self._execute, args=(verb, key, payload, self._visible, self._revision),
                                  name="QonicExtensionOperation", daemon=True)
            self._worker.start()
            if verb in ("invoke", "notice"):
                self._inviting = self._revision
                self.sceneChanged.emit()
        except (OSError, RuntimeError):
            self._clear_watch()
            self._worker = None
            self._operation = ""
            self._problem = "无法启动扩展任务，播放器可继续使用，请稍后重试"
            self.managementChanged.emit()
            self.declined.emit(self._problem)
            if verb in ("release", "scene"):
                self._expired()
                return False
            LOGGER.warning("Could not start the extension operation.")
        self.busyChanged.emit()
        return self._worker is not None

    def _execute(self, verb, key, payload, visible, request):
        result = {"request": request}
        try:
            from qonic_player.extension_host.host import ExtensionHost, HostError, InstallError
            from qonic_player.extension_host.projection import activity, contributions, management
            try:
                if self._host is None:
                    root, options = self._config
                    self._host = ExtensionHost(root, activity_port=self._port(), **options)
                host = self._host
                host.start()
                if verb == "refresh":
                    host.refresh()
                elif verb in ("inspectPackage", "installPackage"):
                    result["visit"] = payload[0]
                    if verb == "inspectPackage":
                        result["review"] = host.files.inspect(payload[1])
                    else:
                        result["review"] = host.files.install(payload[1], accepted=payload[2])
                elif verb == "sourceFailed":
                    if key in host.active:
                        host._callback_failure(key)
                        host.failures[key] = "来源初始化失败，请检查运行组件和界面资源"
                        host._sync_links()
                elif verb == "clearArchive":
                    from qonic_player.extension_host.archives import clear
                    clear(host, key, confirmed=payload)
                    result["feedback"] = "已清除此扩展在当前档案中的数据"
                elif verb == "invoke":
                    result["feedback"] = host.invoke(key)
                    result["proposal"] = host.scenes.prepare(key.partition("/")[0], request)
                elif verb == "scene":
                    ticket, seq, action, values, presented = payload
                    result["seq"] = seq
                    result["snapshot"] = host.scenes.dispatch(ticket, action, values, presented)
                elif verb == "release":
                    if not host.scenes.release(payload):
                        host._callback_failure(payload.owner)
                        host._sync_links()
                        raise HostError("扩展页面关闭失败，已停止运行")
                elif verb == "simulate":
                    host.simulate(key, **payload)
                    result["snapshot"] = host.scenes.refresh()
                elif verb == "activity":
                    result["error"] = host.project_activity()
                    result["snapshot"] = host.scenes.refresh()
                elif verb in ("notice", "notice_ack"):
                    owner = host.notice_action(key, "dismiss" if verb == "notice_ack" and payload == "open"
                                               else payload)
                    if owner:
                        result["proposal"] = host.scenes.prepare(owner, request)
                elif verb != "restore":
                    host.operate(key, verb)
            except (HostError, InstallError) as exc:
                result["error"] = str(exc)
            if self._host is not None:
                scenes = self._host.scenes
                if scenes.current(scenes.ticket):
                    result["ticket"] = scenes.ticket
                result["music"] = tuple(s.context._music for s in self._host.active.values()
                                        if s.context._music is not None)
                result.update(contributions(self._host))
                result.update(activity(self._host))
                if visible:
                    result.update(management(self._host))
        except BaseException:
            result["error"] = "扩展服务暂不可用，播放器可继续使用"
        if self._disposed or self._timed_out:
            if self._host is not None:
                self._host.close()
            return
        try:
            self._completed.emit(result)
        except RuntimeError:
            if self._host is not None:
                self._host.close()

    def _project(self, result):
        if self._disposed:
            return
        if self._music is not None and "music" in result:
            try:
                self._music.reconcile(result["music"])
            except ValueError as exc:
                self._failed_sources.extend(getattr(exc, "owners", ()))
                self.declined.emit("音乐源登记失败，请核对来源身份、运行组件和界面资源")
        if self._menus != result.get("menus", []):
            self._menus = result.get("menus", [])
            self.menusChanged.emit()
        if self._unread != result.get("unread", ""):
            self._unread = result.get("unread", "")
            self.unreadChanged.emit()
        if result.get("pulse") is not None:
            self.reminder.emit(result["pulse"])

    def _clear_watch(self):
        if self._watch is not None:
            self._watch.stop()
            self._watch.deleteLater()
            self._watch = None

    @Slot()
    def _expired(self):
        self._clear_watch()
        self._timed_out = True
        self._stop_feeds()
        self._detach()
        self._release_after_pending()
        self._problem = "扩展响应超时，请重启后重试"
        self.declined.emit(self._problem)
        self._operation = ""
        self._rows = []
        self._project({"music": ()})
        self.managementChanged.emit()
        self.busyChanged.emit()

    @Slot(object)
    def _finish(self, result):
        if self._disposed or self._timed_out or result["request"] != self._revision:
            return
        self._clear_watch()
        self._finishing = True
        verb = self._operation
        self._worker = None
        self._operation = ""
        self._project(result)
        try:
            self._bind_feeds(result)
        except Exception:
            self._stop_feeds()
            self.declined.emit("扩展无法接收播放器事件，播放仍可继续")
        if verb in ("inspectPackage", "installPackage"):
            if self._visible and result.get("visit") == self._visit:
                self._review = result.get("review", {})
            elif self._host:
                self._host.files.cancel()
        if self._visible:
            self._rows = result.get("rows", [])
            self._archives = result.get("archives", [])
            self._recovery = result.get("recovery", self._recovery)
            self._problem = result.get("error") or result.get("problem", "")
            self.managementChanged.emit()
        if result.get("feedback"):
            self.feedback.emit(result["feedback"])
        if result.get("error"):
            LOGGER.warning("An extension operation was declined.")
            if not self._visible or verb in ("scene", "invoke", "release"):
                self.declined.emit(result["error"])
        try:
            self._scene_result(verb, result)
            if (self._view and result.get("ticket") == self._view.ticket and self._player
                    and result.get("seq", self._interaction) >= self._interaction):
                if result.get("card") and not self._activity:
                    from qonic_player.app.viewmodels.extension_activity import PlayerActivity
                    self._activity = PlayerActivity(self, *self._player)
                if self._activity:
                    self._activity.resolve(result.get("card"), result.get("play", False))
        finally:
            self._finishing = False
            self._next()

    def _scene_result(self, verb, result):
        if self._view and result.get("ticket") != self._view.ticket:
            self._detach()
        if verb in ("invoke", "notice"):
            expected, self._inviting = self._inviting, 0
            proposal = result.get("proposal")
            if proposal:
                if (proposal.ticket.request != expected or proposal.ticket != result.get("ticket")
                        or self._view or self._disposed or result.get("error")):
                    self._release = proposal.ticket
                else:
                    try:
                        from .extension_scene import SceneView

                        self._view = SceneView(self, proposal)
                        self.sceneRequested.emit(expected)
                        if self._awaiting(expected) and not self._view.mount:
                            self.rejectScene(expected)
                    except Exception:
                        self._release = proposal.ticket
                        self._detach()
                        self.declined.emit("扩展页面无法加载，已保留原页面")
            self.sceneChanged.emit()
        elif verb in ("simulate", "activity") and self._view and not self._queue:
            if result.get("snapshot") is not None:
                self._view.bridge.project(result["snapshot"])
        elif verb == "scene" and self._view:
            if result.get("error"):
                self._detach()
            elif result.get("seq") == self._latest and result.get("snapshot") is not None:
                self._view.bridge.project(result["snapshot"])

    def _release_after_pending(self):
        if self._closer is not None:
            return
        pending = self._worker

        def release():
            if pending:
                pending.join()
            if self._host is not None:
                self._host.close()

        try:
            self._closer = Thread(target=release, name="QonicExtensionShutdown", daemon=True)
            self._closer.start()
        except (OSError, RuntimeError):
            self._closer = None
            LOGGER.warning("Could not start extension shutdown. Resources may persist until process exit.")

    def close(self, timeout=None):
        if self._disposed:
            return
        if timeout is None:
            # A consenting stream may still have an in-flight 2.5 s drain
            # followed by a database close. The window never joins either.
            timeout = 3.5 if self.observing else .75
        self._disposed = True
        if self._music is not None:
            self._music.reconcile(())
            self._music = None
        self._stop_feeds()
        self._player = None
        self._clear_watch()
        self._detach()
        self._menus, self._rows, self._unread = [], [], ""
        if self._worker is None and (self._host is None or not self._host.active):
            return
        self._release_after_pending()
        closer = self._closer
        if closer is None or timeout <= 0 or not closer.is_alive():
            return

        # Keep the process alive briefly while a pending write or deactivation
        # drains. Only this observer is non-daemon. Never join on the Qt thread.
        def observe():
            closer.join(timeout)
            if closer.is_alive():
                LOGGER.warning("Extension shutdown is still pending. No forced thread termination.")

        try:
            Thread(target=observe, name="QonicExtensionGrace", daemon=False).start()
        except (OSError, RuntimeError):
            LOGGER.warning("Could not observe pending extension shutdown.")
