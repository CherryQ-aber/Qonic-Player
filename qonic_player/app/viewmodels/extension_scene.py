"""Qt-side owner for one approved scene. Imported only for an actual request."""
from __future__ import annotations

import logging

from PySide6.QtCore import QLibraryInfo, QObject, Property, QResource, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtQml import QQmlComponent, QQmlEngine, qmlEngine
from PySide6.QtQuick import QQuickItem
from shiboken6 import isValid

LOGGER = logging.getLogger("qonic_player.extensions")


class _Frame(QObject):
    """An individual swap witness. A queued callback cannot ack a later selection."""

    def __init__(self, bridge, window, action, data):
        super().__init__(bridge)
        self.bridge, self.window = bridge, window
        self.action, self.data = action, data
        window.frameSwapped.connect(self.shown, Qt.QueuedConnection)
        window.update()

    @Slot()
    def shown(self):
        bridge = self.bridge
        if bridge._receipt is not self:
            return
        bridge.cancelPresentation()
        if bridge.active and not bridge.pending and isValid(self.window) and self.window.isExposed() and bridge._view:
            bridge._view.send(self.action, self.data, True)


class Bridge(QObject):
    """The only context object in the private engine. No player, path or window properties."""

    stateChanged = Signal()
    visibilityChanged = Signal()
    pendingChanged = Signal()
    mediaChanged = Signal()

    def __init__(self, view, proposal):
        super().__init__(view)
        self._view, self._state, self._demo = view, proposal.state, proposal.demo
        self._assets = proposal.assets
        self._active = self._playing = self._reduced = self._pending = False
        self._receipt = None
        self._media, self._cover = {}, ""

    @Property("QVariantMap", notify=mediaChanged)
    def mediaInfo(self):
        return self._media

    def media(self, info, preview):
        if (info, preview) == (self._media, self._cover):
            return
        self._media, self._cover = info, preview
        self.mediaChanged.emit()

    @Property("QVariantMap", notify=stateChanged)
    def state(self):
        return self._state

    @Property(bool, notify=visibilityChanged)
    def active(self):
        return self._active

    @Property(bool, notify=visibilityChanged)
    def playing(self):
        return self._playing

    @Property(bool, notify=visibilityChanged)
    def reducedMotion(self):
        return self._reduced

    @Property(bool, constant=True)
    def demo(self):
        return self._demo

    @Property(bool, constant=True)
    def integrated(self):
        """Only advertise the two optional visual hosts, never their identities."""
        return bool(self._view and self._view.regions)

    @Slot(str, str, result=QUrl)
    def asset(self, name, fallback):
        if self._view and name == "@media" and self._cover:
            return QUrl(self._cover)
        name = name if name in self._assets else fallback
        if not self._view or name not in self._assets:
            return QUrl()
        return QUrl(f"qrc:{self._view.prefix}/{name}")

    @Property(bool, notify=pendingChanged)
    def pending(self):
        return self._pending

    def set_pending(self, value):
        if value != self._pending:
            self._pending = value
            self.pendingChanged.emit()

    def update(self, active, playing, reduced):
        if not active:
            self.cancelPresentation()
        if (active, playing, reduced) != (self._active, self._playing, self._reduced):
            self._active, self._playing, self._reduced = active, playing, reduced
            self.visibilityChanged.emit()

    def project(self, state):
        self.cancelPresentation()
        self._state = state
        self.stateChanged.emit()

    @Slot(str, "QVariantMap", result=bool)
    def send(self, action, data):
        self.cancelPresentation()
        return bool(self._view and self._view.send(action, data, False))

    @Slot(str, "QVariantMap", result=bool)
    def presented(self, action, data):
        self.cancelPresentation()
        if (not self.active or self.pending or not self._view
                or action not in self._view.presented or not isValid(self._view.item) or not self._view.item.isVisible()):
            return False
        window = self._view.item.window()
        if not window or not window.isExposed():
            return False
        self._receipt = _Frame(self, window, action, data)
        return True

    @Slot()
    def cancelPresentation(self):
        if self._receipt:
            receipt, self._receipt = self._receipt, None
            if isValid(receipt.window):
                receipt.window.frameSwapped.disconnect(receipt.shown)
            receipt.deleteLater()

    @Slot()
    def close(self):
        if self._view and self._view.live:
            self._view.model.leaveScene()


class SceneView(QObject):
    """Private engine and unique resource prefix per request, created on the GUI thread."""

    def __init__(self, model, proposal):
        super().__init__(model)
        self.model, self.ticket = model, proposal.ticket
        self.presented, self.replaceable = proposal.presented, proposal.replaceable
        self.entry = proposal.entry
        self.image = _images.setdefault(self.ticket.digest, proposal.archive)
        self.sources = _sources.setdefault(self.ticket.digest, proposal.sources)
        _mounts[self.ticket.digest] = _mounts.get(self.ticket.digest, 0) + 1
        self.prefix = "/qonic_scene_" + self.ticket.token
        self.compiler_prefix = "/qonic_types_" + proposal.compiler_token
        self._compiling = False
        self.bridge = Bridge(self, proposal)
        self.engine = self.item = self.component = self.mount = None
        self.regions = ()
        self.parts = ()
        self.live = self._registered = self._closed = False
        self._deadline = QTimer(self, singleShot=True, interval=8000)
        self._deadline.timeout.connect(self._failed)

    def load(self, mount, backdrop=None, header=None):
        if (self._closed or self.engine or not isinstance(mount, QQuickItem)
                or not mount.window() or mount.thread() != self.thread()):
            return self._failed()
        self.mount = mount
        if backdrop is not None or header is not None:
            self.regions = (backdrop, header)
            if (any(not isinstance(target, QQuickItem) or target.thread() != self.thread()
                    or target.window() is not mount.window() for target in self.regions)
                    or backdrop is header or mount in self.regions):
                return self._failed()
        self._registered = QResource.registerResourceData(self.image, self.prefix)
        if not self._registered:
            return self._failed()
        # A fresh URL for every composite QML type grows Qt's process-wide
        # footprint. The private compiler needs static QML for lazy types
        # through engine teardown. Asset URLs (including shaders) and the
        # command ticket stay unique per visit.
        if self.compiler_prefix in _compilers:
            # A cancelled asynchronous compilation has not retired yet.
            self.compiler_prefix = "/qonic_types_" + self.ticket.token
        self._compiling = QResource.registerResourceData(self.sources, self.compiler_prefix)
        if not self._compiling:
            return self._failed()
        _compilers.add(self.compiler_prefix)
        # No inheritance from the host engine's rootContext or import paths.
        self.engine = QQmlEngine(self)
        self.engine.setImportPathList(["qrc:/qt/qml", QLibraryInfo.path(QLibraryInfo.QmlImportsPath)])
        self.engine.rootContext().setContextProperty("sceneBridge", self.bridge)
        self.component = QQmlComponent(self.engine, self.engine)
        self.component.statusChanged.connect(self._loaded, Qt.QueuedConnection)
        self._deadline.start()
        self.component.loadUrl(QUrl(f"qrc:{self.compiler_prefix}/{self.entry}"), QQmlComponent.Asynchronous)
        if not self.component.isLoading():
            self._loaded()

    @Slot()
    def _loaded(self):
        if self._closed or self.item is not None or self.component.isLoading():
            return
        self._deadline.stop()
        if self.component.isReady() and isValid(self.mount):
            try:
                item = self.component.create()
                if isinstance(item, QQuickItem):
                    self.item = item
                    item.setParent(self.engine)
                    # React only after Qt has finished the destructors. Reparenting
                    # a dying QQuickItem inside its destroyed signal is unsafe.
                    item.destroyed.connect(self._failed, Qt.QueuedConnection)
                    item.setVisible(False)
                    item.setParentItem(self.mount)
                    if not self._project_regions():
                        return self._failed()
                    self.mount.widthChanged.connect(self._resize)
                    self.mount.heightChanged.connect(self._resize)
                    self.mount.destroyed.connect(self._failed)
                    self._resize()
                    if hasattr(item, "editingChanged"):
                        item.editingChanged.connect(self.model.sceneEditingChanged)
                    self.model.sceneReady.emit(self.ticket.request)
                    return
                if item is not None:
                    item.deleteLater()
            except RuntimeError:
                LOGGER.warning("Scene composition failed.")
        self._failed()

    def _project_regions(self):
        # Both items remain owned by the private root. Only their visual parent
        # changes. Older scenes have neither property and keep the single slot.
        if not self.regions:
            return True
        keys = ("sceneBackdrop", "sceneHeader")
        if all(self.item.metaObject().indexOfProperty(key) < 0 for key in keys):
            return True
        parts = tuple(self.item.property(key) for key in keys)
        if (parts[0] is parts[1] or any(
                not isinstance(part, QQuickItem) or not isValid(part)
                or part.parentItem() is not self.item or qmlEngine(part) is not self.engine
                for part in parts)):
            return False
        if not all(isValid(target) and target.window() is self.mount.window() for target in self.regions):
            return False
        self.parts = parts
        for part, target in zip(parts, self.regions):
            target.destroyed.connect(self._failed)
            part.destroyed.connect(self._failed, Qt.QueuedConnection)
            part.setParentItem(target)
        return True

    @Slot()
    def _resize(self):
        if not self._closed and isValid(self.mount) and self.item and isValid(self.item):
            self.item.setSize(self.mount.size())

    @Slot()
    def _failed(self):
        if self._closed or self.model._view is not self:
            return
        if self.live:
            self.model.leaveScene()
            self.model.declined.emit("扩展页面已关闭，已返回播放器")
        else:
            self.model.rejectScene(self.ticket.request)

    def attached(self):
        # destroyed is handled after C++ teardown. A queued input or consent
        # can run first, when Python wrappers still exist but their items do not.
        if (self._closed or self.item is None or self.mount is None or not isValid(self.item)
                or not isValid(self.mount) or self.item.parentItem() is not self.mount):
            return False
        window = self.mount.window()
        return window is not None and all(
            isValid(part) and isValid(target) and part.parentItem() is target and target.window() is window
            for part, target in zip(self.parts, self.regions))

    def send(self, action, data, presented):
        return self.live and self.attached() and self.model.send_scene(self, action, data, presented)

    def show(self):
        if not self.attached():
            self._failed()
            return False
        self.live = True
        self.item.setVisible(True)
        if self.attached():
            self.item.forceActiveFocus(Qt.OtherFocusReason)
        if not self.attached():
            self._failed()
            return False
        return True

    def release(self):
        if self._closed:
            return
        self._closed, self.live = True, False
        self._deadline.stop()
        self.bridge._view = None
        self.bridge.update(False, False, self.bridge.reducedMotion)
        if self.item is not None and isValid(self.item):
            self.item.setVisible(False)
            for part in self.parts:
                if isValid(part):
                    part.setParentItem(self.item)
            self.item.setParentItem(None)
            # QML can call close() from a handler. Never delete its sender on that stack.
            self.item.deleteLater()
        self.parts = self.regions = ()
        if self.engine and isValid(self.engine):
            self.engine.destroyed.connect(self._retired)
            self.engine.deleteLater()
        else:
            self._retired()

    def _unmount_sources(self):
        if self._compiling:
            if not QResource.unregisterResourceData(self.sources, self.compiler_prefix):
                _source_readers.add(self.ticket.digest)
            _compilers.discard(self.compiler_prefix)
            self._compiling = False

    @Slot()
    def _retired(self):
        self._unmount_sources()
        if self._registered:
            # Deregistration removes the namespace even when a Qt async image
            # reader still owns a reference. Keep the backing buffer in that case.
            if not QResource.unregisterResourceData(self.image, self.prefix):
                _retained.add(self.ticket.digest)
            self._registered = False
        digest = self.ticket.digest
        _mounts[digest] -= 1
        if not _mounts[digest]:
            del _mounts[digest]
            if digest not in _retained:
                del _images[digest]
            if digest not in _source_readers:
                del _sources[digest]
        self.image = self.sources = None
        self.deleteLater()


# A reader that outlives its engine may dereference the original RCC buffer.
# Reuse that exact immutable buffer on subsequent mounts of the same digest.
_images: dict[str, bytes] = {}
_mounts: dict[str, int] = {}
_retained: set[str] = set()
_sources: dict[str, bytes] = {}
_compilers: set[str] = set()
_source_readers: set[str] = set()
