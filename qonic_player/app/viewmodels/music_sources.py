"""GUI ownership of active sources. Each browser has its own cancellation lane."""
from __future__ import annotations

import logging

from PySide6.QtCore import QObject, Property, QUrl, Signal, Slot

from ..services.catalog_runtime import CatalogPolicy, CatalogRuntime
from ... import __version__
from ...runtime import layout
from .catalog_view_model import CatalogViewModel


class RegistrationFailure(ValueError):
    def __init__(self, owners):
        super().__init__("音乐源登记失败，请核对来源身份、运行组件和界面资源")
        self.owners = tuple(owners)


class MusicSourceRegistry(QObject):
    changed = Signal()
    returnLocal = Signal()
    notice = Signal(str)

    def __init__(self, host):
        super().__init__(host)
        # A QObject returned by a QML slot otherwise transfers to the JavaScript
        # engine. The application owns this view through shutdown.
        from PySide6.QtQml import QJSEngine
        QJSEngine.setObjectOwnership(host, QJSEngine.CppOwnership)
        self.host = host
        self._engine = self._root = self._thumbnails = self._images = None
        self._diagnostics = self._journal = None
        self._platform = host if host.managed else None
        self._panels = {}
        if host._online:
            host._online.sourceNotice.connect(self.notice)
        self._browsers = {}
        self._bindings = {}
        self._current = host.sourceId
        if self._current:
            self._browsers[self._current] = host

    def configure(self, engine, root, thumbnails):
        self._engine, self._root, self._thumbnails = engine, root, thumbnails

    def enable_diagnostics(self, root):
        # Only the explicitly opted-in source debug launcher configures this hook.
        self._diagnostics = root

    @Property(QObject, notify=changed)
    def platform(self):
        return self._platform

    @Property("QVariantMap", notify=changed)
    def panels(self):
        return self._panels

    @Property("QVariantList", notify=changed)
    def entries(self):
        rows = []
        for key, view in self._browsers.items():
            binding = self._bindings.get(key)
            rows.append(dict(id=key, name=view.sourceName, owner=binding.owner if binding else "",
                             version=binding.version if binding else __version__,
                             icon=binding.icon if binding else "", managed=view.managed,
                             available=not binding or view.managed or binding.source.available, **view.features))
        return rows

    @Property(QObject, notify=changed)
    def current(self):
        return self._browsers.get(self._current)

    @Slot(str, result=QObject)
    def browser(self, key):
        binding = self._bindings.get(key)
        if binding and (binding.retired.is_set() or
                        not self._browsers[key].managed and not binding.source.available):
            return None
        return self._browsers.get(key)

    @Slot(str, result=bool)
    def select(self, key):
        if not self.browser(key):
            return False
        if key != self._current:
            if self.current:
                self.current.setVisible(False)
                if self.current.account:
                    self.current.personalVisible(False)
            self._current = key
            self.changed.emit()
        return True

    def _compile_panels(self, view, resources, names):
        if not self._engine:
            return {}
        from PySide6.QtQml import QQmlComponent
        from hashlib import sha256
        base = layout.qml / "components"
        panels = {}
        for role, name in names.items():
            # Only the authenticated payload is compiled. The virtual base resolves
            # the player's existing controls without an extension import path.
            data = resources[name]
            url = QUrl.fromLocalFile(str(base / ("Source_" + sha256(data).hexdigest() + ".qml")))
            component = QQmlComponent(self._engine, view)
            component.setData(data, url)
            if not component.isReady():
                raise ValueError("来源界面不可用")
            panels[role] = component
        return panels

    def _add_platform(self, binding):
        key, online = binding.source_id, self.host._online
        if self._platform or key in self._browsers or key in online.sources:
            raise ValueError("历史音乐源已登记")
        policy, provider, catalog, names = binding.factory()
        if policy.provider_id != key or not issubclass(catalog, CatalogViewModel) or not catalog.managed:
            raise ValueError("来源工厂不匹配")
        provider.binding = binding
        runtime = CatalogRuntime()
        runtime.register(policy, provider)
        view = catalog(runtime, key, self)
        runtime.setParent(view)
        view._music_sources = self
        view._retired = binding.retired
        try:
            panels = self._compile_panels(view, binding.components, names)
            online.register(provider)
            view.bind_online(online, self.host._settings)
            if not runtime.enable(key) or binding.retired.is_set():
                raise ValueError("来源已失效")
            online.enable(key)
            view.previewRequested.connect(self.host.previewRequested)
            view.previewWindowRequested.connect(self.host.previewWindowRequested)
            view.searchFinished.connect(self.host.searchFinished)
            if self._engine:
                if self._images is None:
                    from ..services.session_resources import Covers
                    self._images = Covers(self._thumbnails)
                    self._engine.addImageProvider("qonicaccount", self._images)
                view.account.images = self._images
            if self._root:
                view.account.configure_storage(self._root)
            if self._diagnostics:
                try:
                    self._journal = view.open_diagnostics(self._diagnostics)
                except Exception:
                    logging.getLogger(__name__).warning("Optional source diagnostics unavailable.")
        except Exception:
            self._release_platform(view, provider)
            raise
        self._bindings[key] = binding
        self._browsers[key] = self._platform = view
        self._panels = panels
        online.sourcesChanged.emit()

    def _release_platform(self, view, provider):
        online = self.host._online
        try:
            if self._journal:
                self._journal.close()
        finally:
            self._journal = None
            try:
                # Retire before account cleanup can turn the current lease into an auth error.
                online.retire_stream(provider)
                view.dispose()
            finally:
                online.unregister(provider)
                if online.playlists:
                    online.playlists.close()
                    online.playlists.deleteLater()
                    online.playlists = None
                view.deleteLater()

    def _add(self, binding):
        from ...providers.extension_music import ExtensionMusic
        online = self.host._online
        key = binding.owner
        if (key != binding.source.source_id or key in self._browsers or key in online.sources
                or "." not in key or key.startswith("qonic.") or binding.retired.is_set()):
            raise ValueError("音乐源身份不匹配或已登记")
        adapter = ExtensionMusic(binding)
        runtime = CatalogRuntime()
        runtime.register(CatalogPolicy(key, binding.name, adapter.kinds, adapter.capabilities,
                                       search=binding.source.search), adapter)
        view = CatalogViewModel(runtime, key, self)
        runtime.setParent(view)
        view._retired = binding.retired
        view.bind_source(online, self.host._settings, binding.source)
        try:
            if binding.source.available:
                if not runtime.enable(key):
                    raise ValueError("无法启用音乐目录")
                if binding.source.playback:
                    online.register(adapter)
                    online.enable(key)
        except Exception:
            online.unregister(adapter)
            view.dispose()
            view.deleteLater()
            raise
        self._bindings[key] = binding
        self._browsers[key] = view
        online.sourcesChanged.emit()

    def _remove(self, key):
        binding = self._bindings.pop(key)
        binding.retired.set()
        view = self._browsers.pop(key)
        if view is self._platform:
            self._platform, self._panels = None, {}
            self.changed.emit()  # Drop Loader and Connections references before disposing their owner.
            self._release_platform(view, self.host._online.sources[key][0].provider)
            return
        view.dispose()
        view.deleteLater()
        online = self.host._online
        entry = online.sources.get(key)
        if entry and getattr(entry[0].provider, "binding", None) is binding:
            online.unregister(entry[0].provider)

    def reconcile(self, bindings):
        """Publish only completed activations. Never expose handlers through QML."""
        if self.host._disposed or not (bindings or self._bindings):
            return
        from ...extension_host.protected import PlatformBinding, SOURCE_OWNERS
        incoming = {}
        for binding in bindings:
            if binding.retired.is_set():
                continue
            if isinstance(binding, PlatformBinding):
                key = binding.source_id
                expected = SOURCE_OWNERS.get(binding.owner)
            else:
                key, expected = binding.source.source_id, binding.owner
            current = self._bindings.get(key)
            if (key in incoming or key != expected
                    or current is not None and current is not binding and not current.retired.is_set()):
                raise ValueError("音乐源身份不匹配或已登记")
            incoming[key] = binding
        stale = [key for key, old in self._bindings.items() if incoming.get(key) is not old]
        if not stale and len(incoming) == len(self._bindings):
            return
        if self._current in stale:
            self.returnLocal.emit()
            self._current = ""
        for key in stale:
            self._remove(key)
        failures = []
        for key, binding in incoming.items():
            if key not in self._bindings:
                try:
                    if isinstance(binding, PlatformBinding):
                        self._add_platform(binding)
                    else:
                        self._add(binding)
                except Exception:
                    binding.retired.set()
                    failures.append(binding.owner)
        if not self._current:
            self._current = next((key for key in self._browsers if self.browser(key)), "")
        self.changed.emit()
        if failures:
            raise RegistrationFailure(failures)

    def close(self):
        for key in tuple(self._bindings):
            self._remove(key)
        self._browsers.clear()
        self._current = ""
