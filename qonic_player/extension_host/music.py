"""One private music registration per activation. No media goes through the service bus."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from importlib.util import find_spec
from pathlib import Path
from threading import Condition, Event
from time import monotonic

from qonic_extension_api import ErrorCode, MusicBrowse, MusicCheck, MusicResolve, MusicSource, SDKError
from .mailbox import Trace, dispatch
from .package_view import icon_url


def runtime_available(name):
    # A deployment preflight only. Never import WebEngine or launch a page to answer it.
    if type(name) is not str or name != "qt.webengine":
        return False
    try:
        core = find_spec("PySide6.QtWebEngineCore")
        widgets = find_spec("PySide6.QtWebEngineWidgets")
        if not (core and core.origin and widgets and widgets.origin):
            return False
        # The current Windows account adapter uses QWebEngineView (Widgets).
        root = Path(core.origin).parent
        return all((root / name).is_file() for name in (
            "QtWebEngineProcess.exe", "Qt6WebEngineCore.dll", "Qt6WebEngineWidgets.dll",
            "resources/qtwebengine_resources.pak", "resources/qtwebengine_resources_100p.pak",
            "resources/qtwebengine_resources_200p.pak", "resources/icudtl.dat",
            "resources/v8_context_snapshot.bin", "translations/qtwebengine_locales/en-US.pak",
            "translations/qtwebengine_locales/zh-CN.pak"))
    except (ImportError, AttributeError, OSError, ValueError):
        return False


class MusicWorkers:
    """Bound the callbacks of one activation, including availability switches."""

    def __init__(self):
        self._condition = Condition()
        self._running = 0
        self._closed = False
        self._after = None

    @contextmanager
    def claim(self, cancelled):
        with self._condition:
            while not self._closed and not cancelled() and self._running >= 2:
                self._condition.wait(.025)
            if self._closed or cancelled():
                raise TimeoutError
            self._running += 1
        try:
            yield
        finally:
            after = None
            with self._condition:
                self._running -= 1
                if not self._running:
                    after, self._after = self._after, None
                self._condition.notify_all()
            if after:
                after()

    def quiesce(self, cleanup, timeout):
        # Follow the service mailbox rule. Never close a plugin's resources
        # under a callback. The host marks the owner for restart on timeout.
        with self._condition:
            self._closed = True
            self._condition.notify_all()
            if self._condition.wait_for(lambda: not self._running, timeout):
                return True
            self._after = cleanup
            return False


@dataclass(slots=True)
class PlaybackStatus:
    state: str = "idle"


@dataclass(frozen=True, slots=True, eq=False)
class MusicBinding:
    source: MusicSource
    owner: str
    name: str
    version: str
    icon: str
    browse: MusicBrowse
    check: MusicCheck | None
    resolve: MusicResolve | None
    registration: object = field(default_factory=object)
    status: PlaybackStatus = field(default_factory=PlaybackStatus)
    retired: Event = field(default_factory=Event)
    workers: MusicWorkers = field(default_factory=MusicWorkers)

    def switch(self, available):
        if type(available) is not bool:
            raise SDKError(ErrorCode.INVALID_ARGUMENT)
        if self.source.available == available:
            return self
        self.retired.set()
        return replace(self, source=replace(self.source, available=available), retired=Event(), status=PlaybackStatus())

    def invoke(self, callback, request, cancel, timeout):
        """Called on a catalog/resolution worker. Keep a bounded lane per owner."""
        deadline = monotonic() + timeout

        def cancelled():
            return self.retired.is_set() or cancel.is_set() or monotonic() >= deadline

        with self.workers.claim(cancelled):
            if cancelled() or not self.source.available:
                raise TimeoutError
            try:
                with dispatch(Trace(readonly=True, cancelled=cancel)):
                    result = callback(request, cancelled)
            except TimeoutError:
                raise TimeoutError from None
            except BaseException:
                raise RuntimeError("Music request failed") from None
            if cancelled():
                raise TimeoutError
            return result


def register(ctx, source, browse, check, resolve):
    ctx._check_control()
    if "music.sources.v1" not in ctx._grants:
        raise SDKError(ErrorCode.PERMISSION_DENIED)
    spec = ctx._manifest
    if (type(source) is not MusicSource or type(source.source_id) is not str
            or source.source_id != spec.id or spec.id.startswith("qonic.")
            or ctx._music or ctx._retiring):
        raise SDKError(ErrorCode.SOURCE_CONFLICT)
    kinds = source.kinds
    if (type(kinds) is not tuple or not 1 <= len(kinds) <= 4
            or not all(type(k) is str and k in ("track", "playlist", "artist", "album") for k in kinds)
            or "track" not in kinds or len(set(kinds)) != len(kinds)
            or not all(type(v) is bool for v in (source.available, source.search, source.playback,
                                                 source.seek, source.lyrics, source.artwork))
            or not callable(browse)
            or (source.playback and not (callable(check) and callable(resolve)))
            or (not source.playback and (source.seek or source.lyrics or source.artwork
                                        or check is not None or resolve is not None))):
        raise SDKError(ErrorCode.SOURCE_INVALID)
    for needed, name in ((True, "catalog"), (source.search, "search"), (source.playback, "playback"),
                         (source.lyrics or source.artwork, "metadata")):
        if needed and "music." + name + ".v1" not in ctx._grants:
            raise SDKError(ErrorCode.PERMISSION_DENIED)
    icon = icon_url(spec.icon, ctx.resource(spec.icon), external=True)
    # Do not retain an SDK value also held by the plugin in the GUI projection.
    if ctx._music_workers is None:
        ctx._music_workers = MusicWorkers()
    item = MusicBinding(replace(source), spec.id, spec.display_name, spec.version, icon, browse, check, resolve,
                        workers=ctx._music_workers)
    ctx._music = item

    def release():
        if ctx._music and ctx._music.registration is item.registration:
            ctx._check_control()
            ctx._drop_music()

    return release
