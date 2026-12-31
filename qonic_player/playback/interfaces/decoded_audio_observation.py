from __future__ import annotations

from collections.abc import Callable
from typing import Protocol, runtime_checkable

from qonic_player.domain.audio.decoded_audio import DecodedAudioFrame

DecodedAudioFrameListener = Callable[[DecodedAudioFrame], None]


@runtime_checkable
class DecodedAudioObservationPort(Protocol):
    """Optional read-only capability for decoded PCM observation.

    This is intentionally separate from IPlaybackBackend: playback commands
    remain portable while a Qt-specific backend may expose decoded buffers for
    visual analysis.
    """

    def add_decoded_audio_listener(self, listener: DecodedAudioFrameListener) -> None: ...

    def remove_decoded_audio_listener(
        self, listener: DecodedAudioFrameListener
    ) -> None: ...
