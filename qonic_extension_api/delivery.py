"""Opt-in SDK 1.1 transactional outbox. No shared broker or cross-database writes."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from hashlib import sha256
import json
import re
from time import time_ns
from types import MappingProxyType
from typing import TYPE_CHECKING
from uuid import uuid4

from .capabilities import compatible
from .errors import ErrorCode, SDKError
from .services import Field, Payload

if TYPE_CHECKING:
    from sqlite3 import Connection

_KEY = Field("business", "business_key")
_DIGEST = Field("digest", "fingerprint")
_REF = Field("result", "reference")
_NAME = re.compile("[a-z][a-z0-9_]{0,31}")
_DOMAIN = re.compile(r"[a-z][a-z0-9_-]{0,30}(?:\.[a-z][a-z0-9_-]{0,30})+")
_ZERO = "0" * 32


def _now():
    return time_ns() // 1_000_000


class DeliveryState(StrEnum):
    WAITING = "waiting"
    OFFLINE = "offline"
    PROCESSING = "processing"
    AWAITING_ACK = "awaiting_ack"
    SUCCEEDED = "succeeded"
    DENIED = "denied"
    UNKNOWN = "result_unknown"
    RETRY = "retry"
    RESTRICTED = "restricted"
    MANUAL = "manual"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    CONFLICT = "conflict"


@dataclass(frozen=True, slots=True)
class Delivery:
    """One persisted record. An empty request ID means no admission was recorded."""
    key: str
    state: DeliveryState
    digest: str
    request_id: str
    correlation_id: str
    created_ms: int
    attempts: int
    last_result: str
    next_ms: int
    needs_receipt: bool
    receipt: Payload | None = field(repr=False)


def _canonical(payload):
    return json.dumps(dict(payload), separators=(",", ":"), sort_keys=True, allow_nan=False)


def business_digest(payload: Payload) -> str:
    """Stable content comparison for a typed, already validated scalar command."""
    if type(payload) not in (dict, MappingProxyType) or not 1 <= len(payload) <= 16:
        raise SDKError(ErrorCode.INVALID_PAYLOAD)
    data = {}
    for k, v in payload.items():
        if (len(data) >= 16 or type(k) is not str or not _NAME.fullmatch(k)
                or not (type(v) is bool or type(v) is int and -(2**53) < v < 2**53
                        or type(v) is str and (_KEY.accepts(v) or _DIGEST.accepts(v) or _REF.accepts(v)
                                               or _NAME.fullmatch(v)))):
            raise SDKError(ErrorCode.INVALID_PAYLOAD)
        data[k] = v
    return sha256(_canonical(data).encode("ascii")).hexdigest()


def _transaction(db):
    if not db.in_transaction:
        raise RuntimeError("Supply the open local business transaction")


def _require_format(db, *, initializing=False):
    # A later SDK could have upgraded this archive between two service wakes.
    row = db.execute("SELECT version FROM e7_format WHERE slot=1").fetchone()
    if row is None and initializing:
        return False
    if row is None or type(row[0]) is not int or row[0] != 1:
        raise ValueError("Unsupported delivery format")
    return True


def _scalar_field(field):
    if (type(field) is not Field or type(field.name) is not str or not _NAME.fullmatch(field.name)
            or type(field.kind) is not str or type(field.choices) is not tuple):
        return False
    if field.kind == "choice":
        return (1 <= len(field.choices) <= 16
                and all(type(v) is str and _NAME.fullmatch(v) for v in field.choices)
                and len(set(field.choices)) == len(field.choices))
    return not field.choices and field.kind in ("bool", "int", "business_key", "fingerprint", "reference")


def _valid_reply(reply, digest):
    return (type(reply) in (dict, MappingProxyType) and set(reply) == {"status", "digest", "receipt", "result"}
            and reply["status"] in ("succeeded", "denied", "conflict", "expired", "unknown", "missing", "restricted")
            and reply["digest"] == digest and _KEY.accepts(reply["receipt"]) and _REF.accepts(reply["result"])
            and (reply["status"] in ("succeeded", "denied")) == (reply["receipt"] != _ZERO))


@dataclass(frozen=True, slots=True)
class Outbox:
    """One immutable delivery route. The SDK never opens another extension's storage."""
    caller: str
    profile: str
    service_id: str
    operation: str
    receipt_query: str
    fields: tuple[Field, ...]
    minimum: str = "1.0.0"

    def __post_init__(self):
        compatible(self.minimum, self.minimum)
        if (any(type(v) is not str for v in (self.caller, self.profile, self.service_id,
                                             self.operation, self.receipt_query))
                or not _DOMAIN.fullmatch(self.caller) or len(self.caller) > 96
                or not re.fullmatch("[a-z][a-z0-9_-]{0,55}", self.profile)
                or not _DOMAIN.fullmatch(self.service_id) or len(self.service_id) > 128
                or self.service_id.count(".") < 2 or self.minimum.startswith("0.")
                or not self.service_id.endswith(".v" + self.minimum.split(".")[0])
                or not _NAME.fullmatch(self.operation) or not _NAME.fullmatch(self.receipt_query)
                or self.operation == self.receipt_query or type(self.fields) is not tuple
                or not 1 <= len(self.fields) <= 16
                or not all(_scalar_field(f) for f in self.fields)
                or len({f.name for f in self.fields}) != len(self.fields)
                or Field("epoch", "business_key") not in self.fields):
            raise SDKError(ErrorCode.INVALID_ARGUMENT)

    @property
    def _route(self):
        return _canonical(dict(caller=self.caller, profile=self.profile, service=self.service_id,
                               major=int(self.minimum.split(".")[0]), operation=self.operation))

    def prepare(self, db: Connection) -> None:
        """Create once inside the owner's transaction. Never consume its user_version."""
        _transaction(db)
        db.execute("CREATE TABLE IF NOT EXISTS e7_format (slot INTEGER PRIMARY KEY CHECK(slot=1), version INTEGER)")
        if _require_format(db, initializing=True):
            db.execute("SELECT route,business,attempt,needs_receipt,receipt FROM e7_outbox LIMIT 0")
            db.execute("SELECT route,business,digest,count FROM e7_conflict LIMIT 0")
            return
        db.execute("""CREATE TABLE e7_outbox(
            route TEXT NOT NULL, business TEXT NOT NULL, content TEXT NOT NULL, digest TEXT NOT NULL,
            correlation TEXT NOT NULL, created_ms INTEGER NOT NULL, state TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0, attempt TEXT NOT NULL DEFAULT '',
            request_id TEXT NOT NULL DEFAULT '', last_result TEXT NOT NULL DEFAULT '',
            next_ms INTEGER NOT NULL DEFAULT 0, needs_receipt INTEGER NOT NULL DEFAULT 0,
            receipt TEXT, pending INTEGER NOT NULL DEFAULT 1, PRIMARY KEY(route,business))""")
        db.execute("CREATE INDEX e7_due ON e7_outbox(route,pending,next_ms,created_ms,business)")
        db.execute("""CREATE TABLE e7_conflict(route TEXT NOT NULL, business TEXT NOT NULL,
                    digest TEXT NOT NULL, count INTEGER NOT NULL, PRIMARY KEY(route,business))""")
        db.execute("INSERT INTO e7_format VALUES(1,1)")

    def _content(self, payload):
        if type(payload) not in (dict, MappingProxyType) or len(payload) != len(self.fields):
            raise SDKError(ErrorCode.INVALID_PAYLOAD)
        values = {f.name: payload.get(f.name) for f in self.fields}
        if not all(f.accepts(values[f.name]) for f in self.fields):
            raise SDKError(ErrorCode.INVALID_PAYLOAD)
        return values

    def enqueue(self, db: Connection, key: str, payload: Payload, *, correlation_id: str | None = None,
                now_ms: int | None = None) -> DeliveryState:
        """Stage a permanent intent in the caller transaction. Never commit or send here."""
        _transaction(db)
        _require_format(db)
        now = _now() if now_ms is None else now_ms
        if (not _KEY.accepts(key) or key == _ZERO or type(now) is not int or not 0 <= now < 2**53
                or correlation_id is not None and not _KEY.accepts(correlation_id)):
            raise SDKError(ErrorCode.INVALID_ARGUMENT)
        data = self._content(payload)
        content, digest = _canonical(data), business_digest(data)
        existing = db.execute("SELECT content,digest FROM e7_outbox WHERE route=? AND business=?",
                              (self._route, key)).fetchone()
        if existing:
            if existing[0] == content and existing[1] == digest:
                return self.read(db, key).state
            db.execute("""INSERT INTO e7_conflict VALUES(?,?,?,1) ON CONFLICT(route,business)
                          DO UPDATE SET digest=excluded.digest,count=count+1""", (self._route, key, digest))
            return DeliveryState.CONFLICT
        db.execute("""INSERT INTO e7_outbox(route,business,content,digest,correlation,created_ms,state)
                      VALUES(?,?,?,?,?,?,?)""", (self._route, key, content, digest, correlation_id or uuid4().hex,
                                                now, DeliveryState.WAITING))
        return DeliveryState.WAITING

    def read(self, db: Connection, key: str) -> Delivery | None:
        """Return the current local observation, not a live assertion of ownership."""
        _require_format(db)
        if not _KEY.accepts(key):
            raise SDKError(ErrorCode.INVALID_ARGUMENT)
        row = db.execute("""SELECT state,digest,request_id,correlation,created_ms,attempts,last_result,
                         next_ms,needs_receipt,receipt,content,pending
                         FROM e7_outbox WHERE route=? AND business=?""",
                         (self._route, key)).fetchone()
        if not row:
            return None
        reply = None
        if row[9] is not None:
            if type(row[9]) is not str or len(row[9]) > 1024 or type(row[10]) is not str or len(row[10]) > 4096:
                raise ValueError("Invalid stored delivery")
            try:
                reply = json.loads(row[9])
                data = self._content(json.loads(row[10]))
            except (SDKError, RecursionError) as exc:
                raise ValueError("Invalid stored delivery") from exc
            if (not _valid_reply(reply, row[1]) or row[0] != reply["status"]
                    or row[0] not in ("succeeded", "denied", "expired", "conflict", "restricted")
                    or _canonical(data) != row[10] or business_digest(data) != row[1]
                    or not _KEY.accepts(row[2]) or not _KEY.accepts(row[3])
                    or type(row[4]) is not int or not 0 <= row[4] < 2**53
                    or type(row[5]) is not int or not 1 <= row[5] <= 32
                    or row[6] != reply["result"] or row[7] or row[8] or row[11]):
                raise ValueError("Invalid stored receipt")
            reply = MappingProxyType(reply)
        elif row[0] in (DeliveryState.SUCCEEDED, DeliveryState.DENIED):
            raise ValueError("Missing stored receipt")
        return Delivery(key, DeliveryState(row[0]), *row[1:8], bool(row[8]), reply)

    def cancel(self, db: Connection, key: str) -> bool:
        """Cancel only when execution is known not to have started."""
        _transaction(db)
        _require_format(db)
        if not _KEY.accepts(key):
            raise SDKError(ErrorCode.INVALID_ARGUMENT)
        return bool(db.execute("""UPDATE e7_outbox SET state='cancelled',pending=0,next_ms=0
            WHERE route=? AND business=? AND pending=1 AND needs_receipt=0
            AND state IN ('waiting','offline','restricted','retry')""", (self._route, key)).rowcount)
