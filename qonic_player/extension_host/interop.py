"""One registry per host/profile. Only an authenticated activation owns an endpoint."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
import re
from threading import RLock
from time import monotonic, time_ns
from uuid import uuid4
from weakref import ref

from qonic_extension_api import (
    BusinessEvent, Call, Completion, ErrorCode, Handler, Payload, Release, Request, SDKError,
    Service, ServiceStatus, compatible,
)

from .contracts import snapshot_fields, validate
from .mailbox import MAX_PEERS, Counters, Mailbox, Trace, dispatch, trace
from .manifest import Manifest
from .requests import Ledger

_ID = re.compile("[a-f0-9]{32}")


def _identifier(value: str | None = None) -> str:
    if value is None:
        return trace().correlation or uuid4().hex
    if type(value) is not str or not _ID.fullmatch(value):
        raise SDKError(ErrorCode.INVALID_ARGUMENT)
    return value


def _name(value: str) -> str:
    if type(value) is not str or not 1 <= len(value) <= 128:
        raise SDKError(ErrorCode.INVALID_ARGUMENT)
    return value


@dataclass(slots=True)
class Binding:
    owner: Endpoint
    contract: Service
    handlers: dict[str, Handler]
    token: str
    sequence: int = 0


class Registry:
    """The host serializes lifecycle. Workers hold the routing lock only for bookkeeping."""

    def __init__(self, wake: Callable[[], None] | None = None, *, clock=monotonic):
        self.lock = RLock()
        self.stats = Counters()
        self._wake = wake
        self._wake_pending = False
        self._peers: dict[str, Endpoint] = {}
        self._quarantined: set[str] = set()
        self._catalog: dict[str, tuple[Service, ErrorCode]] = {}
        self.bindings: dict[str, Binding] = {}
        self.failed: set[str] = set()
        self.ledger = Ledger(self, clock)

    def notify_host(self) -> None:
        with self.lock:
            if self._wake_pending or self._wake is None:
                return
            self._wake_pending = True
        try:
            self._wake()
        except RuntimeError:
            with self.lock:
                self._wake_pending = False  # The Qt receiver has been retired.

    def sync(self, providers: Mapping[str, Service], failures: set[str], blocked: Mapping[str, ErrorCode]) -> None:
        with self.lock:
            new = {key: (service, ErrorCode.PROVIDER_FAILED if service.provider in failures or
                         service.provider in self.failed else blocked.get(service.provider, ErrorCode.SERVICE_DISABLED))
                   for key, service in providers.items()}
            prior, self._catalog = self._catalog, new
            for key in prior.keys() | new.keys():
                if prior.get(key) != new.get(key) and key not in self.bindings:
                    self._changed(key)

    def attach(self, spec: Manifest, grants: frozenset[str]) -> Endpoint:
        with self.lock:
            if spec.id in self._peers or spec.id in self._quarantined:
                raise SDKError(ErrorCode.STALE_GENERATION)
            if len(self._peers) + len(self._quarantined) >= MAX_PEERS:
                raise SDKError(ErrorCode.QUEUE_FULL)
            endpoint = Endpoint(self, spec, grants)
            self._peers[spec.id] = endpoint
            return endpoint

    def missing(self, spec: Manifest) -> list[str]:
        with self.lock:
            return [key for key, need in spec.contracts.consumes.items() if not need.optional
                    and (key not in self.bindings or not need.accepts(self.bindings[key].contract))]

    def commit(self, peer: Endpoint) -> None:
        """Publish all registrations atomically, only after activate and host.ready succeeded."""
        with self.lock:
            peer._require()
            if self.missing(peer._spec):
                raise SDKError(ErrorCode.DEPENDENCY_MISSING)
            if peer._offers.keys() != peer._spec.contracts.provides.keys():
                raise SDKError(ErrorCode.PROVIDER_FAILED)
            if peer._offers.keys() & self.bindings.keys():
                raise SDKError(ErrorCode.SERVICE_CONFLICT)
            peer._ready = True
            self.bindings.update(peer._offers)
            for key in peer._offers:
                self._changed(key)
            for key in peer._watchers:
                peer._status_changed(key)

    def _changed(self, key: str) -> None:
        for peer in self._peers.values():
            peer._views.pop(key, None)
            if peer._ready and key in peer._watchers:
                peer._status_changed(key)

    def _remove(self, binding: Binding) -> None:
        key = binding.contract.service_id
        if self.bindings.get(key) is not binding:
            return
        del self.bindings[key]
        self.ledger.withdraw(binding=binding)
        for peer in tuple(self._peers.values()):
            peer._lane.discard_matching(binding.token)
            need = peer._spec.contracts.consumes.get(key)
            if peer._ready and need and not need.optional:
                # Revoke the entire required chain immediately. The ordinary
                # control worker subsequently performs plugin shutdown in reverse.
                self._invalidate(peer)
        self._changed(key)

    def _invalidate(self, peer: Endpoint) -> None:
        if not peer._live:
            return
        peer._live = peer._ready = False
        peer._lane.stop()
        self.ledger.withdraw(peer=peer)
        for binding in tuple(peer._offers.values()):
            self._remove(binding)
        peer._offers.clear()
        peer._subscriptions.clear()
        peer._watchers.clear()
        peer._refresh = None
        peer._dirty = False
        peer._views.clear()

    def fail(self, peer: Endpoint) -> None:
        with self.lock:
            if not peer._live:
                return
            self.failed.add(peer._id)
            self._invalidate(peer)
        self.notify_host()

    def collect_failures(self) -> set[str]:
        with self.lock:
            self._wake_pending = False
            failed, self.failed = self.failed, set()
            return failed

    def retire(self, peer: Endpoint, cleanup: Callable[[], None], timeout: float = .15) -> bool:
        with self.lock:
            if self._peers.get(peer._id) is not peer:
                return True
            self._invalidate(peer)
            self._peers.pop(peer._id)
            if not self._peers:
                self.ledger.stop_idle_timer()
            self.failed.discard(peer._id)
            self._quarantined.add(peer._id)

        def deferred():
            try:
                cleanup()
            finally:
                with self.lock:
                    self._quarantined.discard(peer._id)

        if not peer._lane.quiesce(deferred, timeout):
            return False
        with self.lock:
            self._quarantined.discard(peer._id)
        return True


class Endpoint:
    """The only service interface exposed to one activation. Never hand out a binding."""

    def __init__(self, registry: Registry, spec: Manifest, grants: frozenset[str]):
        self._registry = ref(registry)
        self._spec, self._grants, self._id = spec, grants, spec.id
        self._live, self._ready = True, False
        self._offers: dict[str, Binding] = {}
        self._views: dict[str, Service] = {}
        self._subscriptions: dict[tuple[str, str], tuple[str, Callable]] = {}
        self._watchers: dict[str, tuple[str, Callable]] = {}
        self._refresh: tuple[object, Callable] | None = None
        self._dirty = False
        self._lane = Mailbox(registry.lock, registry.stats, self._abort)

    def _abort(self) -> None:
        registry = self._registry()
        if registry:
            registry.fail(self)

    def _router(self) -> Registry:
        router = self._registry()
        if router is None:
            raise SDKError(ErrorCode.STALE_GENERATION)
        return router

    def _require(self, permission: str = "", *, ready: bool = False) -> None:
        cancel = trace().cancelled
        if (not self._live or self._router()._peers.get(self._id) is not self
                or cancel is not None and cancel.is_set()):
            raise SDKError(ErrorCode.STALE_GENERATION)
        if permission and permission not in self._grants:
            raise SDKError(ErrorCode.PERMISSION_DENIED)
        if ready and not self._ready:
            raise SDKError(ErrorCode.CAPABILITY_UNAVAILABLE)

    def _retire(self, cleanup: Callable[[], None], timeout: float) -> bool:
        return self._router().retire(self, cleanup, timeout)

    def _listen(self, action, check_control):
        router = self._router()
        with router.lock:
            self._require("control.refresh")
            if self._refresh or not callable(action):
                raise SDKError(ErrorCode.INVALID_ARGUMENT)
            token = object()
            self._refresh = token, action

        def release():
            with router.lock:
                if self._refresh and self._refresh[0] is token:
                    check_control("control.refresh")
                    self._require("control.refresh")
                    self._refresh = None
                    self._dirty = False
        return release

    def _request_refresh(self):
        router = self._router()
        with router.lock:
            self._require("control.refresh", ready=True)
            if trace().readonly:
                raise SDKError(ErrorCode.PERMISSION_DENIED)
            if not self._refresh:
                raise SDKError(ErrorCode.CAPABILITY_UNAVAILABLE)
            if self._dirty:
                return False
            self._dirty = True
        router.notify_host()
        return True

    def _project(self):
        # Control lane only. Never execute plugin code under the routing lock.
        with self._router().lock:
            if not self._ready or not self._dirty or not self._refresh:
                return
            self._dirty = False
            action = self._refresh[1]
        action()

    def _need(self, key: str):
        self._require("services.use")
        need = self._spec.contracts.consumes.get(_name(key))
        if need is None:
            raise SDKError(ErrorCode.PERMISSION_DENIED)
        return need

    def provide(self, service_id: str, handlers: Mapping[str, Handler]) -> Release:
        table = snapshot_fields(handlers, 32, ErrorCode.INVALID_ARGUMENT)
        if any(not callable(v) for v in table.values()):
            raise SDKError(ErrorCode.INVALID_ARGUMENT)
        router = self._router()
        with router.lock:
            self._require("services.provide")
            contract = self._spec.contracts.provides.get(_name(service_id))
            if not contract or trace().readonly:
                raise SDKError(ErrorCode.PERMISSION_DENIED)
            if service_id in self._offers or service_id in router.bindings:
                raise SDKError(ErrorCode.SERVICE_CONFLICT)
            if {op.name for op in contract.operations if op.mode != "event"} != table.keys():
                raise SDKError(ErrorCode.INVALID_ARGUMENT)
            if any(op.mode == "event" for op in contract.operations):
                self._require("events.publish")
            token = uuid4().hex
            item = self._offers[service_id] = Binding(self, contract, table, token)
            if self._ready:
                router.bindings[service_id] = item
                router._changed(service_id)
        if self._ready:
            router.notify_host()
        return self._release("provide", service_id, token)

    def _release(self, kind: str, key: str | tuple[str, str], token: str) -> Release:
        reference = ref(self)

        def remove() -> None:
            peer = reference()
            if not peer or not peer._live:
                return
            router = peer._router()
            with router.lock:
                peer._require({"provide": "services.provide", "watch": "services.use",
                               "subscribe": "events.subscribe"}[kind])
                if trace().readonly:
                    raise SDKError(ErrorCode.PERMISSION_DENIED)
                if kind == "provide":
                    binding = peer._offers.get(key)
                    if not binding or binding.token != token:
                        return
                    del peer._offers[key]
                    router._remove(binding)
                else:
                    entries = peer._watchers if kind == "watch" else peer._subscriptions
                    if key in entries and entries[key][0] == token:
                        del entries[key]
                        peer._lane.discard_matching(token)
                    return
            router.notify_host()

        return remove

    def discover(self, service_id: str, *, minimum: str | None = None) -> ServiceStatus:
        router = self._router()
        with router.lock:
            need = self._need(service_id)
            if minimum is not None:
                compatible(need.minimum, minimum)  # Validate even while uninstalled.
            entry = router.bindings.get(service_id)
            if not entry:
                item = router._catalog.get(service_id)
                if not item:
                    return ServiceStatus(service_id, None, None, ErrorCode.SERVICE_NOT_FOUND)
                contract, reason = item
            else:
                contract, reason = entry.contract, None
            if not need.accepts(contract) or minimum is not None and not compatible(contract.version, minimum):
                reason = ErrorCode.VERSION_INCOMPATIBLE
            if reason:
                return ServiceStatus(service_id, contract.version, None, reason)
            if service_id not in self._views:
                visible = tuple(op for op in contract.operations if (op.name, op.mode) in need.operations
                                and (op.mode != "event" or "events.subscribe" in self._grants))
                self._views[service_id] = replace(contract, operations=visible, generation=entry.token)
            return ServiceStatus(service_id, contract.version, self._views[service_id], None)

    def watch(self, service_id: str, action: Callable[[ServiceStatus], None]) -> Release:
        router = self._router()
        with router.lock:
            self._need(service_id)
            if not callable(action) or service_id in self._watchers or trace().readonly:
                raise SDKError(ErrorCode.INVALID_ARGUMENT)
            token = uuid4().hex
            self._watchers[service_id] = token, action
            if self._ready:
                self._status_changed(service_id)
            return self._release("watch", service_id, token)

    def _status_changed(self, key: str) -> None:
        token = self._watchers[key][0]

        def update():
            router = self._router()
            with router.lock:
                watcher = self._watchers.get(key)
                if not self._ready or not watcher or watcher[0] != token:
                    return
                status = self.discover(key)
            watcher[1](status)

        try:
            self._lane.post(("status", token), update)
        except SDKError:
            self._router().stats.dropped += 1

    def subscribe(self, service_id: str, event: str, action: Callable[[BusinessEvent], None]) -> Release:
        router = self._router()
        with router.lock:
            need = self._need(service_id)
            self._require("events.subscribe")
            if (_name(event), "event") not in need.operations or trace().readonly:
                raise SDKError(ErrorCode.PERMISSION_DENIED)
            key = (service_id, event)
            if not callable(action) or key in self._subscriptions or len(self._subscriptions) >= 32:
                raise SDKError(ErrorCode.INVALID_ARGUMENT)
            token = uuid4().hex
            self._subscriptions[key] = token, action
            return self._release("subscribe", key, token)

    def _deliver(self, message: BusinessEvent, token: str, path: Trace) -> None:
        router = self._router()
        with router.lock:
            entry = router.bindings.get(message.service_id)
            current = self._subscriptions.get((message.service_id, message.event_type))
            if (not self._ready or not entry or entry.token != message.scope or not current
                    or current[0] != token):
                router.stats.dropped += 1
                return
            router.stats.delivered += 1
        with dispatch(path):
            current[1](message)

    def publish(self, service_id: str, event: str, payload: Payload, *, correlation_id: str | None = None) -> int:
        router = self._router()
        with router.lock:
            self._require("events.publish", ready=True)
            entry = self._offers.get(_name(service_id))
            if not entry or trace().readonly or not entry.contract.supports(_name(event), "event"):
                raise SDKError(ErrorCode.PERMISSION_DENIED)
            op = next(op for op in entry.contract.operations if op.name == event)
        data, correlation = validate(op.inputs, payload), _identifier(correlation_id)
        with router.lock:
            self._require("events.publish", ready=True)
            if router.bindings.get(service_id) is not entry:
                raise SDKError(ErrorCode.STALE_GENERATION)
            entry.sequence += 1
            message = BusinessEvent(uuid4().hex, service_id, event, self._id, time_ns() // 1_000_000,
                                    correlation, entry.sequence, entry.token, data)
            delivered = 0
            for peer in router._peers.values():
                listener = peer._subscriptions.get((service_id, event))
                if not peer._ready or not listener or not peer.discover(service_id).available:
                    continue
                try:
                    path = trace().forward(self._id, peer._id, correlation, False, fact=True)
                    peer._lane.post(("job", message.event_id, listener[0], entry.token),
                                    lambda p=peer, t=listener[0], route=path: p._deliver(message, t, route))
                except SDKError:
                    router.stats.dropped += 1
                else:
                    delivered += 1
            return delivered

    def _submit(self, service, mode, operation, payload, timeout_ms, correlation_id, key, on_result):
        if (type(service) is not Service or type(timeout_ms) is not int or not 1 <= timeout_ms <= 30_000
                or on_result is not None and not callable(on_result)):
            raise SDKError(ErrorCode.INVALID_ARGUMENT)
        router = self._router()
        with router.lock:
            self._require("services.use", ready=True)
            self._need(service.service_id)
            if self._views.get(service.service_id) is not service:
                raise SDKError(ErrorCode.STALE_GENERATION)
            if not service.supports(_name(operation), mode):
                raise SDKError(ErrorCode.PERMISSION_DENIED)
            op = next(op for op in service.operations if op.name == operation)
        data = validate(op.inputs, payload)
        request = Request(uuid4().hex, _identifier(correlation_id), self._id, service.service_id,
                          operation, mode, timeout_ms, key, data)
        with router.lock:
            self._require("services.use", ready=True)
            entry = router.bindings.get(service.service_id)
            if not entry or self._views.get(service.service_id) is not service or entry.token != service.generation:
                raise SDKError(ErrorCode.STALE_GENERATION)
            return router.ledger.submit(self, entry, op, request, on_result)

    def query(self, service: Service, operation: str, payload: Payload, *, timeout_ms: int = 1000,
              correlation_id: str | None = None, on_result: Completion | None = None) -> Call:
        return self._submit(service, "query", operation, payload, timeout_ms, correlation_id, None, on_result)

    def command(self, service: Service, operation: str, payload: Payload, *, idempotency_key: str,
                timeout_ms: int = 1000, correlation_id: str | None = None, on_result: Completion | None = None) -> Call:
        if type(idempotency_key) is not str or not _ID.fullmatch(idempotency_key):
            raise SDKError(ErrorCode.INVALID_ARGUMENT)
        return self._submit(service, "command", operation, payload, timeout_ms, correlation_id,
                            idempotency_key, on_result)
