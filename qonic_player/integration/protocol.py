from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping


PROTOCOL_VERSION = 1
QONIC_PLAYER_SERVER_NAME = "qonic-player-v1"
QONIC_AUDIO_SERVER_NAME = "qonic-audio-v1"
MAX_MESSAGE_BYTES = 1024 * 1024


class IpcCommand(str, Enum):
    ACTIVATE_PLAYER = "activate_player"
    DESKTOP_REQUEST = "desktop_request"
    OPEN_IN_QONIC_AUDIO = "open_in_qonic_audio"
    PLAY_IN_QONIC_PLAYER = "play_in_qonic_player"
    QUEUE_IN_QONIC_PLAYER = "queue_in_qonic_player"
    GET_NOW_PLAYING = "get_now_playing"
    GET_PLAYBACK_STATE = "get_playback_state"
    METADATA_CHANGED = "metadata_changed"


class IpcProtocolError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class IpcRequest:
    request_id: str
    command: IpcCommand
    payload: Mapping[str, Any] = field(default_factory=dict)
    version: int = PROTOCOL_VERSION

    def __post_init__(self) -> None:
        if not self.request_id.strip():
            raise ValueError("request_id must not be empty")
        if self.version != PROTOCOL_VERSION:
            raise ValueError("unsupported protocol version")

    def to_bytes(self) -> bytes:
        return _encode(
            {
                "version": self.version,
                "requestId": self.request_id,
                "command": self.command.value,
                "payload": dict(self.payload),
            }
        )

    @classmethod
    def from_bytes(cls, data: bytes) -> "IpcRequest":
        message = _decode(data)
        version = _require_version(message)
        request_id = _require_string(message, "requestId")
        command_text = _require_string(message, "command")
        try:
            command = IpcCommand(command_text)
        except ValueError as error:
            raise IpcProtocolError("UNKNOWN_COMMAND", command_text) from error
        payload = message.get("payload", {})
        if not isinstance(payload, dict):
            raise IpcProtocolError("INVALID_PAYLOAD", "payload must be an object")
        return cls(request_id, command, payload, version)


@dataclass(frozen=True, slots=True)
class IpcResponse:
    request_id: str
    ok: bool
    result: Mapping[str, Any] = field(default_factory=dict)
    error_code: str = ""
    error_message: str = ""
    version: int = PROTOCOL_VERSION

    def __post_init__(self) -> None:
        if not self.request_id.strip():
            raise ValueError("request_id must not be empty")
        if self.ok and (self.error_code or self.error_message):
            raise ValueError("successful response must not contain an error")
        if not self.ok and not self.error_code:
            raise ValueError("failed response requires an error code")

    @classmethod
    def success(
        cls, request_id: str, result: Mapping[str, Any] | None = None
    ) -> "IpcResponse":
        return cls(request_id, True, result or {})

    @classmethod
    def failure(cls, request_id: str, code: str, message: str) -> "IpcResponse":
        return cls(request_id, False, {}, code, message)

    def to_bytes(self) -> bytes:
        message: dict[str, Any] = {
            "version": self.version,
            "requestId": self.request_id,
            "ok": self.ok,
        }
        if self.ok:
            message["result"] = dict(self.result)
        else:
            message["error"] = {
                "code": self.error_code,
                "message": self.error_message,
            }
        return _encode(message)

    @classmethod
    def from_bytes(cls, data: bytes) -> "IpcResponse":
        message = _decode(data)
        version = _require_version(message)
        request_id = _require_string(message, "requestId")
        ok = message.get("ok")
        if not isinstance(ok, bool):
            raise IpcProtocolError("INVALID_RESPONSE", "ok must be a boolean")
        if ok:
            result = message.get("result", {})
            if not isinstance(result, dict):
                raise IpcProtocolError("INVALID_RESPONSE", "result must be an object")
            return cls(request_id, True, result, version=version)
        error = message.get("error")
        if not isinstance(error, dict):
            raise IpcProtocolError("INVALID_RESPONSE", "error must be an object")
        return cls(
            request_id,
            False,
            {},
            _require_string(error, "code"),
            _require_string(error, "message", allow_empty=True),
            version,
        )


def _encode(message: Mapping[str, Any]) -> bytes:
    try:
        encoded = json.dumps(
            message,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8") + b"\n"
    except (TypeError, ValueError) as error:
        raise IpcProtocolError("INVALID_MESSAGE", "message is not JSON serializable") from error
    if len(encoded) > MAX_MESSAGE_BYTES:
        raise IpcProtocolError("MESSAGE_TOO_LARGE", "IPC message exceeds the size limit")
    return encoded


def _decode(data: bytes) -> dict[str, Any]:
    if not data or len(data) > MAX_MESSAGE_BYTES:
        raise IpcProtocolError("INVALID_MESSAGE", "IPC message is empty or too large")
    try:
        message = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise IpcProtocolError("INVALID_JSON", "IPC message is not valid UTF-8 JSON") from error
    if not isinstance(message, dict):
        raise IpcProtocolError("INVALID_MESSAGE", "IPC message must be an object")
    return message


def _require_version(message: Mapping[str, Any]) -> int:
    version = message.get("version")
    if version != PROTOCOL_VERSION:
        raise IpcProtocolError(
            "UNSUPPORTED_VERSION",
            f"expected protocol version {PROTOCOL_VERSION}",
        )
    return PROTOCOL_VERSION


def _require_string(
    message: Mapping[str, Any], key: str, *, allow_empty: bool = False
) -> str:
    value = message.get(key)
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        raise IpcProtocolError("INVALID_MESSAGE", f"{key} must be a string")
    return value
