"""Typed contracts for first-party services. No host, Qt, futures or plugin instances."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
import re
from types import MappingProxyType
from typing import Literal, Protocol

from .errors import ErrorCode

_REFERENCE = re.compile(r"[a-z][a-z0-9_]{0,23}(?:\.[a-z][a-z0-9_]{0,23}){1,3}")
_CAPTION = re.compile(r"[\u3400-\u9fffA-Za-z0-9 ·_-]{1,48}")


def _reference(value) -> bool:
    return type(value) is str and _REFERENCE.fullmatch(value) is not None


@dataclass(frozen=True, slots=True)
class DisplayItem:
    """Public catalog card. References name reviewed resources, never locations."""

    item: str
    caption: str
    art: str
    owned: bool
    masked: bool

    def __post_init__(self):
        if (not _reference(self.item) or not _reference(self.art)
                or type(self.caption) is not str or not _CAPTION.fullmatch(self.caption)
                or self.caption.strip() != self.caption or re.search(r"[0-9]{6}", self.caption)
                or type(self.owned) is not bool or type(self.masked) is not bool
                or self.masked and self.owned):
            raise ValueError("Invalid display item")


Payload = Mapping[str, bool | int | str | tuple[DisplayItem, ...]]


@dataclass(frozen=True, slots=True)
class Field:
    """One exact field in a reviewed contract. Only query results can carry display pages."""

    name: str
    kind: Literal["bool", "int", "choice", "business_key", "fingerprint", "reference", "offset",
                  "limit", "display_page"]
    choices: tuple[str, ...] = ()

    def accepts(self, value: object) -> bool:
        """Validate one detached value without type coercion or an unbounded traversal."""
        if self.kind == "display_page":
            if type(value) is not tuple or len(value) > 32:
                return False
            for card in value:
                if type(card) is not DisplayItem:
                    return False
                try:
                    card.__post_init__()
                except (ValueError, AttributeError):
                    return False
            return True
        return bool(self.kind == "bool" and type(value) is bool
                    or self.kind == "int" and type(value) is int and -(2**53) < value < 2**53
                    or self.kind == "choice" and type(value) is str and value in self.choices
                    or self.kind == "business_key" and type(value) is str and re.fullmatch("[0-9a-f]{32}", value)
                    or self.kind == "fingerprint" and type(value) is str and re.fullmatch("[0-9a-f]{64}", value)
                    or self.kind == "reference" and _reference(value)
                    or self.kind == "offset" and type(value) is int and 0 <= value <= 100_000
                    or self.kind == "limit" and type(value) is int and 1 <= value <= 32)


@dataclass(frozen=True, slots=True)
class Operation:
    """Exact input and output fields. An event only has input fields."""

    name: str
    mode: Literal["query", "command", "event"]
    inputs: tuple[Field, ...]
    outputs: tuple[Field, ...] = ()


@dataclass(frozen=True, slots=True)
class Service:
    """Read-only descriptor, scoped to one consumer and registration when discovered."""

    service_id: str
    provider: str
    version: str
    operations: tuple[Operation, ...]
    generation: str = field(default="", repr=False)

    def supports(self, name: str, mode: str) -> bool:
        """Return whether this view contains the named operation in the given mode."""
        return any(op.name == name and op.mode == mode for op in self.operations)


@dataclass(frozen=True, slots=True)
class ServiceStatus:
    """Service is present only when the requested version and operations are available."""

    service_id: str
    version: str | None
    service: Service | None
    error: ErrorCode | None

    @property
    def available(self) -> bool:
        return self.service is not None and self.error is None


@dataclass(frozen=True, slots=True)
class Request:
    """One authenticated submission. Timeout includes queue residence."""

    request_id: str
    correlation_id: str
    caller: str
    service_id: str
    operation: str
    mode: Literal["query", "command"]
    timeout_ms: int
    idempotency_key: str | None
    payload: Payload = field(repr=False)
    schema_version: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "payload", MappingProxyType(dict(self.payload)))


@dataclass(frozen=True, slots=True)
class BusinessEvent:
    """One transient fact. Sequence numbers restart with the publisher's registration."""

    event_id: str
    service_id: str
    event_type: str
    producer: str
    occurred_at_ms: int
    correlation_id: str
    sequence: int
    scope: str
    payload: Payload = field(repr=False)
    schema_version: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "payload", MappingProxyType(dict(self.payload)))


@dataclass(frozen=True, slots=True)
class Outcome:
    """A terminal result. RESULT_UNKNOWN retains the interruption in cause."""

    request_id: str
    correlation_id: str
    payload: Payload | None = field(default=None, repr=False)
    error: ErrorCode | None = None
    cause: ErrorCode | None = None

    def __post_init__(self) -> None:
        if self.payload is not None:
            object.__setattr__(self, "payload", MappingProxyType(dict(self.payload)))


class Call(Protocol):
    """A nonblocking observation and cancellation handle. No synchronous wait."""

    @property
    def request_id(self) -> str: ...

    @property
    def result(self) -> Outcome | None:
        """None until terminal. Reading never waits for the provider."""
        ...

    def cancel(self) -> bool:
        """True only for the first cancellation of an outstanding request."""
        ...


Handler = Callable[[Request, Callable[[], bool]], Payload]
Completion = Callable[[Outcome], None]


class Services(Protocol):
    """Activation-scoped operations. Names and shapes come from both reviewed manifests."""

    def provide(self, service_id: str, handlers: Mapping[str, Handler]) -> Callable[[], None]:
        """Register an exact handler table. The returned release revokes this registration only."""
        ...

    def discover(self, service_id: str, *, minimum: str | None = None) -> ServiceStatus:
        """Inspect a declared service, optionally imposing a stricter minimum version."""
        ...

    def watch(self, service_id: str, action: Callable[[ServiceStatus], None]) -> Callable[[], None]:
        """Observe the latest status, including initial state. Intermediate states may coalesce."""
        ...

    def subscribe(self, service_id: str, event: str,
                  action: Callable[[BusinessEvent], None]) -> Callable[[], None]:
        """Subscribe to a declared fact, reconnecting on compatible registrations."""
        ...

    def publish(self, service_id: str, event: str, payload: Payload, *,
                correlation_id: str | None = None) -> int:
        """Return the number of accepted deliveries. There is no replay or durable receipt."""
        ...

    def query(self, service: Service, operation: str, payload: Payload, *, timeout_ms: int = 1000,
              correlation_id: str | None = None, on_result: Completion | None = None) -> Call:
        """Submit a read-only operation without waiting for the provider."""
        ...

    def command(self, service: Service, operation: str, payload: Payload, *, idempotency_key: str,
                timeout_ms: int = 1000, correlation_id: str | None = None,
                on_result: Completion | None = None) -> Call:
        """Submit once. Reconcile unknown results with the provider before retrying."""
        ...
