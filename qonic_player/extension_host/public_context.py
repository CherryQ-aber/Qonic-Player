"""Only the explicit SDK surface reaches a plugin. No management or projection internals."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING
from weakref import ref

from qonic_extension_api import (
    Access, Action, Activity, ErrorCode, Event, Holdings, Media, Release, RhythmFrame, SceneAction, SDKError,
    MusicBrowse, MusicCheck, MusicResolve, MusicSource, Services, Storage,
)

if TYPE_CHECKING:
    from .context import Commands


class PublicContext:
    __slots__ = ("_reference",)

    def __init__(self, context: Commands):
        self._reference = ref(context)

    def _current(self, *, worker_safe=False, inventory=False) -> Commands:
        ctx = self._reference()
        if not ctx:
            raise RuntimeError("Inactive extension")
        ctx._check()
        if not worker_safe and not inventory:
            ctx._check_control()
        if ctx._services is not None:
            from .mailbox import in_callback
            if not ctx._services._live:
                raise SDKError(ErrorCode.STALE_GENERATION)
            if not worker_safe and in_callback():
                raise SDKError(ErrorCode.PERMISSION_DENIED)
        return ctx

    @property
    def capabilities(self) -> Access:
        return self._current(worker_safe=True).capabilities

    @property
    def services(self) -> Services:
        return self._current(worker_safe=True).services

    @property
    def profile(self) -> str:
        return self._current().profile

    @property
    def test_root(self) -> Path | None:
        return self._current().test_root

    @property
    def storage(self) -> Storage:
        return self._current().storage

    @property
    def has_settings(self) -> bool:
        return self._current().has_settings

    @property
    def activity_scope(self) -> str:
        return self._current().activity_scope

    @property
    def activity_suspended(self) -> bool:
        return self._current().activity_suspended

    def inhibit_activity(self, suspended: bool) -> None:
        return self._current().inhibit_activity(suspended)

    def observe_activity(self, consume: Callable[[tuple[Activity, ...]], bool],
                         refresh: Callable[[str], None], *, metadata: bool = False) -> Release:
        return self._current().observe_activity(consume, refresh, metadata=metadata)

    def drain_activity(self) -> None:
        return self._current().drain_activity()

    def capture_metadata(self, enabled: bool) -> None:
        return self._current().capture_metadata(enabled)

    def holdings(self, progress: Callable[[int], None], cancelled: Callable[[], bool]) -> Holdings:
        return self._current(inventory=True).holdings(progress, cancelled)

    def holdings_revision(self) -> int:
        return self._current(inventory=True).holdings_revision()

    def confirm_holdings(self, snapshot: Holdings, expected: int) -> bool:
        return self._current(inventory=True).confirm_holdings(snapshot, expected)

    def wake_activity(self) -> None:
        return self._current(inventory=True).wake_activity()

    def present_media(self, token: str, media: Media, *, play: bool = False) -> None:
        return self._current().present_media(token, media, play=play)

    def hide_media(self) -> None:
        return self._current().hide_media()

    def notice(self, key: str, title: str, detail: str, *, accent: str, special: bool,
               opened: Action, displayed: Action) -> None:
        return self._current().notice(
            key, title, detail, accent=accent, special=special, opened=opened, displayed=displayed)

    def dismiss_notice(self) -> None:
        return self._current().dismiss_notice()

    def on_refresh(self, action: Callable[[], None]) -> Release:
        ctx = self._current()
        return ctx.services._listen(action, ctx._check_control)

    def request_refresh(self) -> bool:
        return self._current(worker_safe=True).services._request_refresh()

    def runtime_available(self, name: str) -> bool:
        from .music import runtime_available
        self._current()
        return runtime_available(name)

    def register_music_source(self, source: MusicSource, browse: MusicBrowse, *,
                              check: MusicCheck | None = None, resolve: MusicResolve | None = None) -> Release:
        from .music import register
        return register(self._current(), source, browse, check, resolve)

    def _music_context(self, capability="music.sources.v1"):
        ctx = self._current()
        if capability not in ctx._grants:
            raise SDKError(ErrorCode.PERMISSION_DENIED)
        return ctx

    def music_source(self) -> MusicSource | None:
        from dataclasses import replace
        ctx = self._music_context()
        return replace(ctx._music.source) if ctx._music else None

    def music_playback_state(self) -> str:
        ctx = self._music_context("music.playback.v1")
        if not ctx._music or not ctx._music.source.playback or ctx._music.retired.is_set():
            raise SDKError(ErrorCode.STALE_GENERATION)
        return ctx._music.status.state

    def set_music_available(self, available: bool) -> None:
        ctx = self._music_context()
        if not ctx._music:
            raise SDKError(ErrorCode.STALE_GENERATION)
        ctx._music = ctx._music.switch(available)

    def resource(self, relative: str) -> bytes:
        return self._current().resource(relative)

    def status(self, text: str, *, guidance: str = "") -> None:
        return self._current().status(text, guidance=guidance)

    def menu(self, key: str, title: str, action: Action, *, icon: str = "extensions",
             order: int = 100, enabled: bool = True, position: str = "personal") -> Release:
        return self._current().menu(key, title, action, icon=icon, order=order, enabled=enabled, position=position)

    def update_menu(self, key: str, *, enabled: bool) -> None:
        return self._current().update_menu(key, enabled=enabled)

    def settings(self, key: str, title: str, description: str, action: Action | None = None) -> Release:
        return self._current().settings(key, title, description, action)

    def subscribe(self, topic: str, action: Callable[[Event], None]) -> Release:
        return self._current().subscribe(topic, action)

    def connected(self, extension_id: str) -> bool:
        return self._current().connected(extension_id)

    def unread(self, key: str, kind: str, *, priority: int = 0) -> None:
        return self._current().unread(key, kind, priority=priority)

    def notify(self, key: str, receipt: str, *, special: bool = False, priority: int = 0) -> bool:
        return self._current().notify(key, receipt, special=special, priority=priority)

    def defer(self, cleanup: Release) -> Release:
        return self._current().defer(cleanup)

    def request_surface(self, key: str) -> bool:
        return self._current().request_surface(key)

    def request_scene(self, key: str) -> bool:
        return self._current().request_scene(key)

    @property
    def demo(self) -> bool:
        return self._current().demo

    def scene(self, key: str, entry: str, action: SceneAction, *,
              presented: tuple[str, ...] = (), replaceable: tuple[str, ...] = ()) -> Release:
        return self._current().scene(key, entry, action, presented=presented, replaceable=replaceable)

    def open_scene(self, key: str) -> None:
        return self._current().open_scene(key)

    def invalidate_scene(self) -> None:
        return self._current().invalidate_scene()

    def leave_scene(self) -> None:
        context = self._current()
        if not context._grants.intersection({"surface", "scene"}):
            raise PermissionError("Capability not declared")
        return context.leave_scene()

    def theme(self, key: str, title: str) -> Release:
        return self._current().theme(key, title)

    def rhythm(self) -> RhythmFrame | None:
        return self._current().rhythm()
