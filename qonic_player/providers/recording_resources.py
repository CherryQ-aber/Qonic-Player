"""Session resources. No artwork URLs, lyric text or authority tokens on disk."""
from dataclasses import dataclass, field
from hashlib import sha256
from io import BytesIO

from ..app.services.online_limits import MAX_ANALYSIS_BYTES
from ..domain.media.provider import Capability, ProviderRef
from ..domain.media.managed import EncodedPages
from ..library.lyrics import LyricsDocument, LyricsReader


@dataclass(frozen=True, slots=True)
class ResourceGrant:
    recording: ProviderRef
    allowed: frozenset[Capability] = frozenset()


@dataclass(frozen=True, slots=True)
class AnalysisMedia:
    """Optional media reply from an adapter after its full delivery checks."""
    data: bytes | EncodedPages = field(repr=False)
    grant: ResourceGrant
    expected_sha256: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class ResourceData:
    recording: ProviderRef
    cover: bytes = field(default=b"", repr=False)
    lyrics: LyricsDocument = field(default_factory=LyricsDocument, repr=False)
    status: str = "无可用同步歌词"


def grant_for(ref):
    return ResourceGrant(ref)


def presentation_grant(item, delivery):
    """Allow first-party display queries only for an accepted playback binding."""
    ref = item.recording
    if not item.checkable or not getattr(delivery, "read_presentation", None):
        return grant_for(ref)
    if ref.scope and not callable(getattr(delivery, "resource_row", None)):
        return ResourceGrant(ref)
    return ResourceGrant(ref, getattr(delivery, "presentation_capabilities", frozenset())
                         & {Capability.ARTWORK, Capability.LYRICS})


def timed_lyrics(text, seconds):
    if not isinstance(text, str) or len(text) > 96000 or text.count("[") > 2000:
        return LyricsDocument()
    rows = [line for line in text.splitlines() if not line.lstrip().startswith("{") and len(line) <= 1024]
    doc = LyricsReader().parse("\n".join(rows), source="online")
    times = {line.timestamp_ms for line in doc.lines if line.timestamp_ms is not None and line.text.strip()}
    if len(times) < 2 or any(line.timestamp_ms is not None and line.timestamp_ms > (seconds+2)*1000
                             for line in doc.lines):
        return LyricsDocument()
    return doc


def fetch(item, grant, cancel, account=None):
    ref = item.recording
    if grant.recording != ref or not item.checkable or cancel.is_set():
        raise ValueError("Unbound recording")
    # Authorized providers supply read_presentation on their own bound delivery.
    return ResourceData(ref, status="尚未确认封面与歌词展示权限")


def verify_analysis(ref: ProviderRef, grant: ResourceGrant, data: bytes | EncodedPages, expected_sha256: str):
    """Only a complete verified recording with a matching local processing grant."""
    if grant.recording != ref or Capability.FULL_ANALYSIS not in grant.allowed:
        raise PermissionError("Recording analysis is not authorized")
    if not isinstance(data, (bytes, EncodedPages)) or not 0 < len(data) <= MAX_ANALYSIS_BYTES:
        raise ValueError("Unverified recording")
    digest = data.hexdigest(sha256()) if isinstance(data, EncodedPages) else sha256(data).hexdigest()
    if digest != expected_sha256:
        raise ValueError("Unverified recording")


def analysis_stream(ref: ProviderRef, grant: ResourceGrant, data: bytes, expected_sha256: str) -> BytesIO:
    verify_analysis(ref, grant, data, expected_sha256)
    return BytesIO(data)
