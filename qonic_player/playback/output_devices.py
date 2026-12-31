from __future__ import annotations

from qonic_player.domain.audio.output_device import AudioOutputDevice
from qonic_player.errors.errors import (
    AudioOutputDeviceUnavailableError,
    AudioOutputError,
)


class AudioOutputDeviceRegistry:
    """Keeps runtime output selection stable across availability refreshes."""

    def __init__(self) -> None:
        self._devices: tuple[AudioOutputDevice, ...] = ()
        self._current_device_id: str | None = None

    @property
    def devices(self) -> tuple[AudioOutputDevice, ...]:
        return self._devices

    @property
    def current_device(self) -> AudioOutputDevice | None:
        if self._current_device_id is None:
            return None
        return next(
            (device for device in self._devices if device.device_id == self._current_device_id),
            None,
        )

    def refresh(
        self,
        devices: tuple[AudioOutputDevice, ...],
        default_device_id: str | None,
    ) -> bool:
        ids = [device.device_id for device in devices]
        if len(ids) != len(set(ids)):
            raise AudioOutputError("Audio output device IDs must be unique")

        previous = (self._devices, self._current_device_id)
        self._devices = devices
        if self._current_device_id not in ids:
            self._current_device_id = (
                default_device_id if default_device_id in ids else None
            )
        return previous != (self._devices, self._current_device_id)

    def select(self, device_id: str) -> bool:
        if not any(device.device_id == device_id for device in self._devices):
            raise AudioOutputDeviceUnavailableError(
                f"Unknown audio output device: {device_id}",
                context={"device_id": device_id},
            )
        if device_id == self._current_device_id:
            return False
        self._current_device_id = device_id
        return True
