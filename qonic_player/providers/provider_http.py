"""Shared bounded HTTP reads. Provider-specific policy and addresses stay in the adapters."""
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from http.client import HTTPConnection, HTTPException, HTTPResponse, HTTPSConnection
from io import BufferedReader, RawIOBase
import re
from ssl import SSLCertVerificationError
from threading import BoundedSemaphore, Event, Lock, Thread, local
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.request import HTTPHandler, HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from ..domain.media.provider import ResolutionError
from ..domain.media.request_budget import current_budget

BLOCK = 1024 * 1024
LIMIT = 32 * BLOCK
_AGENT = "QonicPlayer/0.1 (read-only music catalog; https://github.com/CherryQ-aber)"
request_started = ContextVar("provider_request_started", default=None)
_CONNECT = 3.5
_HEADERS = 4.
_STALL = 4.
_transport = local()
_dials = BoundedSemaphore(3)
_dial_lock = Lock()


class _Stop(Exception):
    def __init__(self, reason):
        self.reason = reason


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _require(condition, reason=ResolutionError.INVALID_MEDIA):
    if not condition:
        raise _Stop(reason)


def _remaining(budget, phase):
    _require(not budget.is_set(), ResolutionError.CANCELLED)
    seconds = budget.remaining()
    if seconds <= 0:
        budget.timeout(phase)
        raise _Stop(ResolutionError.TIMEOUT)
    return seconds


@contextmanager
def _phase(budget, name):
    with budget.activate(), budget.stage(name):
        _remaining(budget, name)
        try:
            yield
            _remaining(budget, name)
        except TimeoutError:
            _require(not budget.is_set(), ResolutionError.CANCELLED)
            budget.timeout(name)
            raise _Stop(ResolutionError.TIMEOUT) from None
        except (OSError, HTTPException):
            _remaining(budget, name)
            raise


class _Reader(RawIOBase):
    """Poll the connected socket on its own worker, including while reading headers."""

    def __init__(self, sock):
        self.sock = sock
        # Keep the usual makefile lifetime: urllib closes the connection as soon
        # as the response takes ownership of its file descriptor.
        self.owner = sock.makefile("rb", buffering=0)

    def makefile(self, mode):
        return BufferedReader(self)

    def readable(self):
        return True

    def readinto(self, buffer):
        budget = current_budget.get()
        if budget is None:
            return self.owner.readinto(buffer)
        phase = budget.stage_name
        until = monotonic() + _STALL
        original = self.sock.gettimeout()
        try:
            while True:
                delay = min(.1, _remaining(budget, phase), until - monotonic())
                if delay <= 0:
                    raise TimeoutError
                self.sock.settimeout(delay)
                try:
                    # SocketIO cannot resume after a timeout. Keep partial headers
                    # in BufferedReader and retry only the same recv, never the GET.
                    return self.sock.recv_into(buffer)
                except TimeoutError:
                    continue
        finally:
            self.sock.settimeout(original)

    def close(self):
        self.owner.close()
        super().close()


class _PlaybackResponse(HTTPResponse):
    def __init__(self, sock, *args, **kwargs):
        super().__init__(_Reader(sock), *args, **kwargs)


class _PlaybackConnection:
    response_class = _PlaybackResponse
    _opening = _abandoned = False
    _failure = None

    def _dial(self, budget, ready):
        try:
            # Retain the standard proxy tunnel, SNI and TLS verification.
            with budget.activate():
                _remaining(budget, "connect")
                super().connect()
        except _Stop as stop:
            self._failure = stop.reason
        except TimeoutError:
            self._failure = ResolutionError.TIMEOUT
        except SSLCertVerificationError:
            # A rejected peer is not an intermittent connection loss.
            self._failure = ResolutionError.ADDRESS
        except (OSError, HTTPException):
            self._failure = ResolutionError.NETWORK
        except Exception:
            self._failure = ResolutionError.UNAVAILABLE
        finally:
            with _dial_lock:
                self._opening = False
                abandoned = self._abandoned
            try:
                if abandoned:
                    super().close()
            finally:
                _dials.release()
                ready.set()

    def request(self, *args, **kwargs):
        # Send the GET within the same limit as DNS, TCP and TLS.
        with _phase(current_budget.get().child(_CONNECT), "connect"):
            return super().request(*args, **kwargs)

    def connect(self):
        # The OS resolver can outlive a socket timeout. Do not let stale DNS/TLS
        # hold the candidate reservation. Only this waiting thread can send a GET.
        budget = current_budget.get()
        ready = Event()
        while not _dials.acquire(timeout=min(.05, _remaining(budget, "connect"))):
            pass
        self._opening = True
        try:
            Thread(target=self._dial, args=(budget, ready), name="qonic-connect", daemon=True).start()
        except RuntimeError:
            self._opening = False
            _dials.release()
            raise _Stop(ResolutionError.UNAVAILABLE) from None
        while not ready.wait(min(.05, _remaining(budget, "connect"))):
            pass
        remaining = _remaining(budget, "connect")
        if self._failure is ResolutionError.TIMEOUT:
            raise TimeoutError
        if self._failure:
            raise _Stop(self._failure)
        self.sock.settimeout(remaining)

    def _tunnel(self):
        _remaining(current_budget.get(), "connect")
        super()._tunnel()

    def close(self):
        with _dial_lock:
            if self._opening:
                # A late transport closes its own socket. Never race the TLS handshake.
                self._abandoned = True
                return
        super().close()

    def getresponse(self):
        budget = current_budget.get().child(_HEADERS)
        response = None
        try:
            with _phase(budget, "headers"):
                response = super().getresponse()
            return response
        except _Stop:
            if response is not None:
                response.close()
            raise


class _HTTP(_PlaybackConnection, HTTPConnection):
    pass


class _HTTPS(_PlaybackConnection, HTTPSConnection):
    pass


class _Plain(HTTPHandler):
    def http_open(self, req):
        return self.do_open(_HTTP, req)


class _Secure(HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_HTTPS, req, context=self._context)


def _get(url: str, cancelled: Event, **headers):
    _require(not cancelled.is_set(), ResolutionError.CANCELLED)
    request = Request(url, headers={"User-Agent": _AGENT, "Accept-Encoding": "identity", **headers})
    budget = current_budget.get()
    try:
        if budget:
            _remaining(budget, "connect")
            # Reuse the worker's default SSL context, never a response, cookie or locator.
            if not hasattr(_transport, "opener"):
                _transport.opener = build_opener(_NoRedirect(), _Plain(), _Secure())
            opener = _transport.opener
            timeout = min(_CONNECT, _remaining(budget, "connect"))
            budget.request()
        else:
            opener, timeout = build_opener(_NoRedirect()), 6
        if observer := request_started.get():
            observer()  # A count only, never the request or its address.
        return opener.open(request, timeout=timeout)
    except HTTPError as error:
        # The caller validates every redirect before issuing another request.
        if budget and error.code == 408:
            budget.timeout(budget.stage_name or "headers")
        return error
    except URLError as error:
        if budget:
            _remaining(budget, "connect")
            if isinstance(error.reason, TimeoutError):
                budget.timeout("connect")
        raise _Stop(ResolutionError.TIMEOUT if isinstance(error.reason, TimeoutError)
                    else ResolutionError.NETWORK) from None


def _status(code):
    if code == 408 and current_budget.get() is not None:
        return ResolutionError.TIMEOUT
    if code in (401, 403, 451):
        return ResolutionError.DENIED
    if code in (404, 410, 429):
        return ResolutionError.UNAVAILABLE
    return ResolutionError.SERVICE_UNAVAILABLE if code >= 500 else ResolutionError.INVALID_MEDIA


def _read(response, limit, cancelled):
    body = bytearray()
    budget = current_budget.get()
    with _phase(budget, "read") if budget else nullcontext():
        while len(body) < limit:
            _require(not cancelled.is_set(), ResolutionError.CANCELLED)
            if budget:
                _remaining(budget, "read")
            chunk = response.read1(min(65536, limit - len(body)))
            if not chunk:
                break
            body.extend(chunk)
    _require(not cancelled.is_set(), ResolutionError.CANCELLED)
    return bytes(body)


def _range(response, start, end, total, cancelled, *, codec="mp3", alternative_type=None,
           inspect_prefix=None):
    _require(response.status == 206, _status(response.status))
    headers = response.headers
    detailed = codec == "flac" or alternative_type is not None
    range_error = ResolutionError.MEDIA_RANGE if detailed else ResolutionError.INVALID_MEDIA
    type_error = ResolutionError.MEDIA_TYPE if codec == "flac" else (
        ResolutionError.MP3_TYPE if detailed else ResolutionError.INVALID_MEDIA)
    for name in ("Content-Range", "Content-Length", "Content-Type", "Content-Encoding"):
        _require(len(headers.get_all(name, [])) <= 1, type_error if name == "Content-Type" else range_error)
    match = re.fullmatch(rf"bytes {start}-{end}/([0-9]{{1,12}})", headers.get("Content-Range", ""))
    length = end - start + 1
    types = {"mp3": ("audio/mpeg",), "flac": ("audio/flac", "audio/x-flac")}
    _require(match and int(match[1]) > end and headers.get("Content-Length") == str(length)
             and headers.get("Content-Encoding", "identity") == "identity"
             and not headers.get("Transfer-Encoding"), range_error)
    mime = headers.get_content_type()
    if mime not in types.get(codec, ()):
        _require(alternative_type and alternative_type(mime, start), type_error)
    _require(total is None or total == int(match[1]),
             ResolutionError.HEADER_SIZE if detailed else ResolutionError.VERSION_MISMATCH)
    block = _read(response, length, cancelled)
    _require(len(block) == length, ResolutionError.NETWORK)
    if not start and inspect_prefix:
        inspect_prefix(block)
    elif not start:
        if codec == "flac":
            _require(block.startswith(b"fLaC"), ResolutionError.FLAC_HEADER)
        else:
            _require(block.startswith(b"ID3") or (len(block) >= 2 and block[0] == 255 and block[1] & 0xE0 == 0xE0),
                     ResolutionError.MP3_HEADER if detailed else ResolutionError.INVALID_MEDIA)
    return block, int(match[1])


def _safe(call, *args):
    try:
        return call(*args)
    except _Stop as stop:
        return stop.reason
    except TimeoutError:
        return ResolutionError.TIMEOUT
    except (OSError, HTTPException):
        return ResolutionError.NETWORK
    except (TypeError, ValueError, KeyError, AttributeError):
        return ResolutionError.INVALID_MEDIA
