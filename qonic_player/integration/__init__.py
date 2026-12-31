"""Versioned local IPC boundary for the Qonic desktop ecosystem."""

from qonic_player.integration.protocol import (
    PROTOCOL_VERSION,
    QONIC_AUDIO_SERVER_NAME,
    QONIC_PLAYER_SERVER_NAME,
    IpcCommand,
    IpcRequest,
    IpcResponse,
)

__all__ = [
    "PROTOCOL_VERSION",
    "QONIC_AUDIO_SERVER_NAME",
    "QONIC_PLAYER_SERVER_NAME",
    "IpcCommand",
    "IpcRequest",
    "IpcResponse",
]
