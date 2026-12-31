from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType


class QonicPlayerError(Exception):
    """Expected failure with a stable application-facing representation."""

    default_code = "QONIC_PLAYER_ERROR"
    default_recoverable = False

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        recoverable: bool | None = None,
        context: Mapping[str, object] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code or self.default_code
        self.message = message
        self.recoverable = (
            self.default_recoverable if recoverable is None else recoverable
        )
        self.context = MappingProxyType(dict(context or {}))


class PlaybackError(QonicPlayerError):
    """Playback command or backend failure."""

    default_code = "PLAYBACK_ERROR"


class MediaLoadError(PlaybackError):
    """A media source could not be loaded for the current playback request."""

    default_code = "PLAYBACK_MEDIA_LOAD_FAILURE"


class MissingMediaError(MediaLoadError):
    """The requested local media resource no longer exists."""

    default_code = "PLAYBACK_MEDIA_NOT_FOUND"


class UnsupportedMediaError(MediaLoadError):
    """The requested media cannot be decoded by the active backend."""

    default_code = "PLAYBACK_UNSUPPORTED_MEDIA"


class AudioOutputError(PlaybackError):
    """Audio output control failed without changing media ownership."""

    default_code = "AUDIO_OUTPUT_FAILURE"
    default_recoverable = True


class AudioOutputDeviceUnavailableError(AudioOutputError):
    """The requested output device is no longer available."""

    default_code = "AUDIO_OUTPUT_DEVICE_UNAVAILABLE"


class SeekError(PlaybackError):
    """A seek request is invalid for the active source."""

    default_code = "PLAYBACK_SEEK_INVALID"
    default_recoverable = True


class BackendError(PlaybackError):
    """Stable fallback for backend failures that have no narrower category."""

    default_code = "PLAYBACK_BACKEND_FAILURE"


class QueueError(QonicPlayerError):
    """Playback queue command or local-media import failure."""

    default_code = "QUEUE_ERROR"
    default_recoverable = True


class SettingsError(QonicPlayerError):
    """Settings persistence failure that must not interrupt playback runtime."""

    default_code = "SETTINGS_PERSISTENCE_FAILURE"
    default_recoverable = True
