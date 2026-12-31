"""Private streaming handoff. Transports and playback bytes never enter the public service bus."""
from __future__ import annotations

from dataclasses import dataclass, field
from threading import Event
from typing import Protocol

from .provider import ProviderRef, ResolutionError
from .track import Track


@dataclass(frozen=True, slots=True)
class VerifiedAudio:
    """Bounded, already verified legacy byte delivery, distinct from SDK inline PCM."""

    data: bytes = field(repr=False)
    item: object
    spec: object


@dataclass(frozen=True, slots=True)
class ManagedTrack(Track):
    """A queue occurrence survives withdrawal without retaining a session, locator or plugin."""

    recording: ProviderRef | None = field(kw_only=True, repr=False)

    def __post_init__(self):
        Track.__post_init__(self)
        if self.file_path or self.recording and self.recording.queue_id != self.track_id:
            raise ValueError("Inconsistent managed recording")


@dataclass(frozen=True, slots=True)
class EncodedPages:
    """Immutable, shallow snapshot of already verified pages for the analysis pipe."""

    parts: tuple[bytes, ...] = field(repr=False)

    def __len__(self):
        return sum(map(len, self.parts))

    def hexdigest(self, hasher):
        for part in self.parts:
            hasher.update(part)
        return hasher.hexdigest()


class ManagedStream(Protocol):
    """One adapter grant. The host pulls inclusive byte ranges under a request budget."""

    size: int
    item: object
    spec: object
    digest: str
    container: str

    def read(self, start: int, end: int, cancel: Event) -> bytes | ResolutionError: ...
    def recheck(self, cancel: Event) -> bool | ResolutionError: ...


def stream_error(stream: ManagedStream, target: ProviderRef):
    """Validate before allocating a page table or starting a transport."""
    if (type(stream.size) is not int or not 0 < stream.size <= 512 * 1024**2
            or stream.spec.size != stream.size):
        return ResolutionError.SIZE
    if stream.item.recording != target:
        return ResolutionError.VERSION_MISMATCH
    if not callable(stream.read) or not callable(stream.recheck):
        return ResolutionError.INVALID_MEDIA
    return None
