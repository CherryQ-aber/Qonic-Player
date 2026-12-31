"""Bounded background dispatch for one SDK outbox route."""
from __future__ import annotations

from collections.abc import Callable
from contextlib import closing, contextmanager
from dataclasses import dataclass
import json
from sqlite3 import Connection, Error as StorageError
from threading import Condition, Event, Thread, current_thread
from time import monotonic
from types import MappingProxyType
from uuid import uuid4

from .delivery import (
    DeliveryState as State, Outbox, _KEY, _canonical, _now, _require_format, _valid_reply, business_digest,
)
from .errors import ErrorCode as Code, SDKError
from .services import Outcome, Payload, Services, ServiceStatus


@dataclass(frozen=True, slots=True)
class _Attempt:
    key: str
    token: str
    digest: str
    content: dict
    correlation: str
    number: int
    query: bool
    deadline: int


class DeliveryWorker:
    """One active owner per route. No permanent timer and at most one call in flight."""

    def __init__(self, outbox: Outbox, connect: Callable[[], Connection],
                 eligible: Callable[[Connection, str, Payload], bool], *,
                 batch: int = 8, max_attempts: int = 12, budget_ms: int = 604_800_000,
                 timeout_ms: int = 1500, clock: Callable[[], int] | None = None) -> None:
        if clock is None:
            clock = _now
        if (type(outbox) is not Outbox or not all(map(callable, (connect, eligible, clock)))
                or any(type(n) is not int or not 1 <= n <= cap for n, cap in (
                    (batch, 32), (max_attempts, 32), (budget_ms, 2_592_000_000), (timeout_ms, 30_000)))):
            raise SDKError(Code.INVALID_ARGUMENT)
        self._box, self._connect, self._eligible = outbox, connect, eligible
        self._batch, self._maximum, self._budget = batch, max_attempts, budget_ms
        self._timeout, self._clock = timeout_ms, clock
        self._gate = Condition()
        self._reply = Event()
        self._thread = self._release = self._services = None
        self._closed = self._started = self._dirty = False
        self._problem = ""

    @property
    def problem(self) -> str:
        """Empty, STORAGE_UNAVAILABLE, RECOVERY_FAILED or WORKER_UNAVAILABLE. Never private errors."""
        return self._problem

    def start(self, services: Services | None, *, on_status: Callable[[ServiceStatus], None] | None = None) -> None:
        """Register once. Pass None when permission was withheld to preserve the local feature."""
        with self._gate:
            if self._closed or self._started or on_status is not None and not callable(on_status):
                raise SDKError(Code.INVALID_ARGUMENT)
            self._services = services
            if services is not None:
                def observed(status):
                    self.wake()
                    if on_status is not None and not self._closed:
                        on_status(status)
                self._release = services.watch(self._box.service_id, observed)
            self._started = True
            if services is None:
                self.wake()

    def wake(self) -> None:
        """Coalesced signal after local commit. No I/O on this thread."""
        with self._gate:
            if not self._started or self._closed:
                return
            self._dirty = True
            if self._thread is None:
                self._thread = Thread(target=self._run, daemon=True, name="QonicDelivery")
                try:
                    self._thread.start()
                except (OSError, RuntimeError):
                    self._thread = None
                    self._problem = "WORKER_UNAVAILABLE"
            self._gate.notify_all()

    def close(self) -> None:
        """Stop new submissions. Unconfirmed work remains recoverable by the next activation."""
        with self._gate:
            if self._closed:
                return
            self._closed = True
            release, self._release = self._release, None
            self._gate.notify_all()
            self._reply.set()
            thread = self._thread
        if release:
            release()
        if thread and thread is not current_thread():
            thread.join(.15)

    @contextmanager
    def _write(self):
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                _require_format(db)
                yield db
                if self._closed:
                    db.rollback()
                else:
                    db.commit()
            except BaseException:
                db.rollback()
                raise

    def _discover(self):
        if self._services is None:
            return None, Code.PERMISSION_DENIED
        try:
            status = self._services.discover(self._box.service_id, minimum=self._box.minimum)
            if status.service and (not status.service.supports(self._box.operation, "command")
                                   or not status.service.supports(self._box.receipt_query, "query")):
                return None, Code.PERMISSION_DENIED
            return status.service, status.error
        except SDKError as exc:
            return None, exc.code

    def _run(self):
        failures = 0
        while True:
            with self._gate:
                if self._closed:
                    self._thread = None
                    return
                self._dirty = False
            try:
                delay = self._turn()
                self._problem, failures = "", 0
            except StorageError:
                self._problem = "STORAGE_UNAVAILABLE"
                failures += 1
                delay = .25 * 2**failures if failures <= 3 else None
            except Exception:
                self._problem, delay = "RECOVERY_FAILED", None
            with self._gate:
                if delay is not None and not self._closed and not self._dirty:
                    self._gate.wait_for(lambda: self._closed or self._dirty, timeout=delay)
                if self._closed or delay is None and not self._dirty:
                    self._thread = None
                    return

    def _turn(self):
        for _ in range(self._batch):
            if self._closed:
                return None
            service, error = self._discover()
            if error == Code.STALE_GENERATION:
                return None
            with self._write() as db:
                attempt, delay = self._claim(db, error)
            if attempt is None:
                if delay == 0:
                    continue
                return delay
            if self._closed:
                return None
            self._submit(service, attempt)
        return .025

    def _claim(self, db, error):
        box = self._box
        blocked = State.RESTRICTED if error == Code.PERMISSION_DENIED else State.OFFLINE
        row = db.execute("""SELECT business,content,digest,correlation,created_ms,state,attempts,
                           next_ms,needs_receipt FROM e7_outbox WHERE route=? AND pending=1
                           AND state<>? ORDER BY next_ms,created_ms,business LIMIT 1""",
                         (box._route, blocked if error else "")).fetchone()
        if row is None:
            return None, None
        key, content, digest, correlation, created, state, count, due, reconcile = row
        where = box._route, key
        now = self._clock()

        def stop(result, reason):
            db.execute("""UPDATE e7_outbox SET pending=0,state=?,last_result=?,next_ms=0
                          WHERE route=? AND business=?""", (result, reason, *where))
            return None, 0

        # A crash can occur anywhere between durable claim and receipt commit.
        # Treat even a claim with no persisted request ID as possibly executed.
        try:
            state = State(state)
            if (state not in (State.WAITING, State.RETRY, State.UNKNOWN, State.OFFLINE, State.RESTRICTED,
                              State.PROCESSING, State.AWAITING_ACK) or reconcile not in (0, 1)
                    or not all(type(v) is int and 0 <= v < 2**53 for v in (created, due, count))
                    or not _KEY.accepts(key) or not _KEY.accepts(correlation)
                    or type(content) is not str or len(content) > 4096):
                raise ValueError
            data = box._content(json.loads(content))
            if _canonical(data) != content or business_digest(data) != digest:
                raise ValueError
        except (TypeError, ValueError, SDKError, RecursionError):
            return stop(State.MANUAL, "INVALID_RECORD")
        reconcile = bool(reconcile or state in (State.PROCESSING, State.AWAITING_ACK, State.UNKNOWN))
        if created > now + 60_000 or due > created + self._budget:
            return stop(State.MANUAL, "CLOCK_CHANGED")
        if now >= created + self._budget or count >= self._maximum:
            return stop(State.MANUAL, "BUDGET_EXHAUSTED")
        if error:
            db.execute("""UPDATE e7_outbox SET state=?,last_result=?,needs_receipt=?
                          WHERE route=? AND business=?""", (blocked, error, int(reconcile), *where))
            return None, 0
        if due > now:
            return None, min((due-now)/1000, 300)
        if self._eligible(db, key, MappingProxyType(data)) is not True:
            return stop(State.MANUAL if reconcile else State.CANCELLED, "INELIGIBLE")
        token = uuid4().hex
        db.execute("""UPDATE e7_outbox SET state='processing',attempt=?,attempts=attempts+1,request_id='',
                      next_ms=0,needs_receipt=1 WHERE route=? AND business=?""", (token, *where))
        return _Attempt(key, token, digest, data, correlation, count+1, reconcile, created + self._budget), None

    def _submit(self, service, attempt):
        box = self._box
        self._reply.clear()
        if self._closed:
            return
        timeout = min(self._timeout, max(1, attempt.deadline - self._clock()))
        kwargs = dict(timeout_ms=timeout, correlation_id=attempt.correlation,
                      on_result=lambda _: self._reply.set())
        try:
            if attempt.query:
                fields = dict(business=attempt.key, digest=attempt.digest, epoch=attempt.content["epoch"])
                call = self._services.query(service, box.receipt_query, fields, **kwargs)
            else:
                call = self._services.command(service, box.operation, attempt.content,
                                              idempotency_key=attempt.key, **kwargs)
        except SDKError as exc:
            self._finish(attempt, Outcome("", attempt.correlation, error=exc.code))
            return
        with self._write() as db:
            db.execute("""UPDATE e7_outbox SET state='awaiting_ack',request_id=?
                          WHERE route=? AND business=? AND attempt=? AND pending=1""",
                       (call.request_id, box._route, attempt.key, attempt.token))
        # Only this independent worker waits. A dropped callback can still leave
        # a terminal Call. No provider lane, GUI or SQLite lock is held here.
        deadline = monotonic() + timeout/1000 + .05
        while not self._closed and call.result is None and monotonic() < deadline:
            self._reply.wait(max(0., deadline-monotonic()))
            self._reply.clear()
        if self._closed:
            return
        outcome = call.result
        if (outcome is None or outcome.request_id != call.request_id
                or outcome.correlation_id != attempt.correlation or self._discover()[0] is not service):
            outcome = Outcome(call.request_id, attempt.correlation, error=Code.RESULT_UNKNOWN)
        self._finish(attempt, outcome)

    def _finish(self, attempt, outcome):
        if self._closed:
            return
        reply, error = outcome.payload, outcome.error
        now = self._clock()
        query = attempt.query or error == Code.RESULT_UNKNOWN
        pending, receipt = True, None
        result = outcome.cause or error
        if error in (Code.INVALID_ARGUMENT, Code.INVALID_PAYLOAD, Code.DEPENDENCY_CYCLE):
            state, pending = State.MANUAL, False
        elif error == Code.PERMISSION_DENIED:
            state = State.RESTRICTED
        elif error:
            state = State.UNKNOWN if query else State.RETRY
        elif not _valid_reply(reply, attempt.digest):
            state, result, query, pending = State.MANUAL, "INVALID_RECEIPT", True, False
        elif reply["status"] == "unknown" or reply["status"] == "missing" and not attempt.query:
            state, result, query = State.UNKNOWN, "UNCONFIRMED", True
        elif reply["status"] == "missing":
            state, result, query = State.RETRY, "NOT_PROCESSED", False
        else:
            state, result = State(reply["status"]), reply["result"]
            receipt, pending, query = _canonical(reply), False, False
        due = 0
        if pending:
            if attempt.number >= self._maximum or now >= attempt.deadline:
                state, pending = State.MANUAL, False
            else:
                due = min(attempt.deadline, now + min(300_000, 250 * 2**(attempt.number-1)))
        with self._write() as db:
            db.execute("""UPDATE e7_outbox SET state=?,last_result=?,next_ms=?,needs_receipt=?,pending=?,receipt=?
                          WHERE route=? AND business=? AND attempt=? AND pending=1""",
                       (state, result, due, int(query), int(pending), receipt,
                        self._box._route, attempt.key, attempt.token))
