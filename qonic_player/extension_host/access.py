"""Activation-scoped policy and the SDK-only view passed to an entry point."""
from __future__ import annotations

from threading import current_thread
from typing import TYPE_CHECKING
from weakref import ref

from qonic_extension_api import CAPABILITIES, ErrorCode, SDKError, compatible

if TYPE_CHECKING:
    from .context import Commands


def grants(requested: frozenset[str], allowed: frozenset[str] | None) -> frozenset[str]:
    """Host policy may narrow a verified manifest. Never add permissions."""
    effective = requested if allowed is None else requested.intersection(allowed)
    while True:
        subset = frozenset(key for key in effective if effective.issuperset(CAPABILITIES[key].dependencies))
        if subset == effective:
            return subset
        effective = subset


class PermissionView:
    def __init__(self, context: Commands):
        self._reference = ref(context)

    def _live(self):
        ctx = self._reference()
        if ctx and ctx._alive and (ctx._services is None or ctx._services._live):
            return ctx
        return None

    @property
    def declared(self) -> frozenset[str]:
        ctx = self._live()
        return ctx._manifest.capabilities if ctx else frozenset()

    @property
    def granted(self) -> frozenset[str]:
        ctx = self._live()
        return ctx._grants if ctx else frozenset()

    def allows(self, capability_id: str, operation: str | None = None, *, minimum: str = "1.0.0") -> bool:
        ctx = self._live()
        if type(capability_id) is not str or operation is not None and type(operation) is not str:
            raise SDKError(ErrorCode.INVALID_ARGUMENT)
        cap = CAPABILITIES.get(capability_id)
        if (not ctx or not ctx._alive or not cap or not cap.version or not compatible(cap.version, minimum)
                or not ctx._grants.issuperset(cap.required_permissions)
                or operation is not None and operation not in cap.supported_operations):
            return False
        # Mirror PublicContext's worker exceptions. A saved Access is a live
        # preflight for this thread, not a transferable control permission.
        if (current_thread() is not ctx._control
                and capability_id not in ("services.use", "services.provide", "events.publish", "events.subscribe",
                                          "capabilities", "control.refresh")
                and operation not in ("holdings", "holdings_revision", "confirm_holdings", "wake_activity")):
            return False
        if ctx._services is not None:
            from .mailbox import in_callback, trace
            route = trace()
            if route.cancelled is not None and route.cancelled.is_set():
                return False
            if capability_id == "control.refresh":
                if operation == "request_refresh":
                    return ctx._services._ready and ctx._services._refresh is not None and not route.readonly
                return (current_thread() is ctx._control and not in_callback()
                        and (operation is None or ctx._services._refresh is None))
            if in_callback() and capability_id not in (
                    "services.use", "services.provide", "events.publish", "events.subscribe", "capabilities"):
                return False
            if route.readonly and (operation in ("services.command", "services.watch")
                                   or capability_id in ("services.provide", "events.publish", "events.subscribe")):
                return False
            if operation in ("services.publish", "services.query", "services.command") and not ctx._services._ready:
                return False
        if capability_id in ("services.provide", "services.use", "events.publish", "events.subscribe"):
            if ctx._services is None or not ctx._services._live:
                return False
            contracts = ctx._manifest.contracts
            if capability_id == "services.provide":
                return bool(contracts.provides)
            if capability_id == "events.publish":
                return any(op.mode == "event" for svc in contracts.provides.values() for op in svc.operations)
            modes = {"services.query": "query", "services.command": "command", "services.subscribe": "event"}
            if operation in modes or capability_id == "events.subscribe":
                return any(mode == modes.get(operation, "event") for item in contracts.consumes.values()
                           for _, mode in item.operations)
            return bool(contracts.consumes)
        if capability_id == "control.refresh":
            return False
        if operation and operation.startswith("sceneBridge.") and not ctx.presenting:
            return False
        if capability_id in ("activity.v1", "media.v1"):
            if not ctx.activity_scope:
                return False
            if operation == "observe_activity":
                return not ctx.activity_suspended and ctx.activity is None
            if operation in ("capture_metadata", "holdings", "holdings_revision", "confirm_holdings"):
                return bool(ctx.activity and ctx.activity.live)
            if operation == "present_media":
                return bool(ctx.presenting)
        if operation == "register_music_source":
            return (not ctx._retiring and ctx._music is None and "music.catalog.v1" in ctx._grants
                    and not ctx._manifest.id.startswith("qonic."))
        if operation in ("set_music_available", "music_playback_state"):
            binding = ctx._music
            return bool(binding and not ctx._manifest.protected_source and not binding.retired.is_set()
                        and (operation != "music_playback_state" or binding.source.playback))
        if operation in ("notify", "unread", "notice", "update_menu"):
            return bool(ctx.menus)
        if operation == "open_scene":
            return bool(ctx.scenes and not ctx._leased)
        if operation in ("request_surface", "request_scene") or capability_id in ("surface", "scene") and not operation:
            return ctx._can_enter and not (
                ctx._leased or ctx.presenting or ctx.requested)
        if capability_id == "rhythm":
            return ctx._can_sample
        return True
