from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DecodedAudioFrame:
    """Plain decoded PCM observation detached from Qt object lifetime.

    The frame is observation-only.  It intentionally has no playback command,
    source URL, player, device or Queue reference.
    """

    pcm: bytes
    sample_rate_hz: int
    channel_count: int
    sample_format: str
    source_generation: int
