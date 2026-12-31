from enum import Enum


class PlaybackErrorOwnership(str, Enum):
    """Identifies which source lifecycle owns the visible playback error."""

    CONFIRMED_SOURCE = "confirmed_source"
    REQUESTED_SOURCE = "requested_source"
    ATTEMPTED_SOURCE = "attempted_source"
