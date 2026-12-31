"""Value contract only. No platform, storage, transport or playback dependencies."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
import re


class Capability(StrEnum):
    CATALOG = "catalog"
    ACCOUNT = "account"
    STREAM = "stream"
    PLAYLIST_READ = "playlist_read"
    PLAYLIST_WRITE = "playlist_write"
    FAVORITES_WRITE = "favorites_write"
    ARTWORK = "artwork"
    LYRICS = "lyrics"
    LIVE_PCM = "live_pcm"
    FULL_ANALYSIS = "full_analysis"
    RESOURCE_CACHE = "resource_cache"
    AUDIO_CACHE = "audio_cache"


class ResolutionError(StrEnum):
    UNAVAILABLE = "unavailable"
    DENIED = "denied"
    AUTH_REQUIRED = "auth_required"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    STALE = "stale"
    VERSION_MISMATCH = "version_mismatch"
    CATALOG_MISMATCH = "catalog_mismatch"
    VARIANT_CHANGED = "variant_changed"
    CATALOG_ACCESS = "catalog_access"
    PURCHASE_REQUIRED = "purchase_required"
    PURCHASE_UNKNOWN = "purchase_unknown"
    SOURCE_UNAVAILABLE = "source_unavailable"
    CATALOG_LICENSE = "catalog_license"
    CATALOG_FEE = "catalog_fee"
    CATALOG_PAIR_MISSING = "catalog_pair_missing"
    CATALOG_INFO_MISSING = "catalog_info_missing"
    CATALOG_RIGHTS_MISSING = "catalog_rights_missing"
    CATALOG_TRIAL_UNKNOWN = "catalog_trial_unknown"
    CATALOG_FILES_MISSING = "catalog_files_missing"
    DELIVERY_ROW_MISSING = "delivery_row_missing"
    DELIVERY_STATUS_MISSING = "delivery_status_missing"
    DELIVERY_TRIAL_UNKNOWN = "delivery_trial_unknown"
    DELIVERY_ID_MISSING = "delivery_id_missing"
    DELIVERY_FEE_MISSING = "delivery_fee_missing"
    DELIVERY_LEVEL_MISSING = "delivery_level_missing"
    DELIVERY_FILE_MISSING = "delivery_file_missing"
    DELIVERY_FILE_UNCONFIRMED = "delivery_file_unconfirmed"
    DELIVERY_DIGEST_MISSING = "delivery_digest_missing"
    DELIVERY_EXPIRY_MISSING = "delivery_expiry_missing"
    DELIVERY_SIZE_MISSING = "delivery_size_missing"
    DELIVERY_TYPE_MISSING = "delivery_type_missing"
    DELIVERY_ENCODING_MISSING = "delivery_encoding_missing"
    DELIVERY_RATE_MISSING = "delivery_rate_missing"
    DELIVERY_BITRATE_MISSING = "delivery_bitrate_missing"
    DELIVERY_REFUSED = "delivery_refused"
    DELIVERY_EMPTY = "delivery_empty"
    DELIVERY_LICENSE = "delivery_license"
    MEDIA_REFUSED = "media_refused"
    MEDIA_REDIRECT = "media_redirect"
    DELIVERY_RECORDING = "delivery_recording"
    DELIVERY_FILE = "delivery_file"
    DELIVERY_TIME = "delivery_time"
    DELIVERY_TIME_INVALID = "delivery_time_invalid"
    DELIVERY_SIZE = "delivery_size"
    DELIVERY_RATE = "delivery_rate"
    DELIVERY_BITRATE = "delivery_bitrate"
    MEDIA_TAG = "media_tag"
    MEDIA_TAG_MISSING = "media_tag_missing"
    MEDIA_TAG_AMBIGUOUS = "media_tag_ambiguous"
    MEDIA_TAG_WEAK = "media_tag_weak"
    MEDIA_CHANGED = "media_changed"
    HEADER_SIZE = "header_size"
    HEADER_RATE = "header_rate"
    HEADER_TIME = "header_time"
    EXPIRED = "expired"
    NETWORK = "network"
    SERVICE_UNAVAILABLE = "service_unavailable"
    INVALID_MEDIA = "invalid_media"
    QUALITY = "quality"
    SIZE = "size"
    FORMAT = "format"
    DECODE = "decode"
    CATALOG_SOURCE = "catalog_source"
    CATALOG_FLAGS = "catalog_flags"
    CATALOG_RESTRICTED = "catalog_restricted"
    CATALOG_TYPE = "catalog_type"
    CATALOG_CODEC = "catalog_codec"
    CATALOG_BITRATE = "catalog_bitrate"
    CATALOG_LENGTH = "catalog_length"
    SAMPLE_RATE = "sample_rate"
    ENCODING = "encoding"
    FLAC_HEADER = "flac_header"
    FLAC_METADATA_SIZE = "flac_metadata_size"
    MEDIA_TYPE = "media_type"
    MEDIA_RANGE = "media_range"
    CHANNELS = "channels"
    BIT_DEPTH = "bit_depth"
    BITRATE_MISSING = "bitrate_missing"
    AVERAGE_BITRATE = "average_bitrate"
    MP3_BITRATE = "mp3_bitrate"
    MP3_HEADER = "mp3_header"
    MP3_TYPE = "mp3_type"
    MEDIA_METADATA = "media_metadata"
    TRIAL = "trial"
    INTEGRITY = "integrity"
    MISSING = "missing"
    ADDRESS = "address"


def valid_provider_id(value: str) -> bool:
    # Existing single-token adapters plus a dotted, manifest-bound extension owner.
    return type(value) is str and bool(
        re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value)
        or (len(value) <= 96 and re.fullmatch(r"[a-z][a-z0-9_-]{0,30}(?:\.[a-z][a-z0-9_-]{0,30})+", value)))


@dataclass(frozen=True, slots=True)
class ProviderRef:
    provider_id: str
    provider_item_id: str
    recording_version: str
    # Random per-login namespace plus occurrence, never a credential or user ID.
    scope: str = field(default="", repr=False)
    # An anonymous playlist can also contain the same recording twice. Keep the
    # occurrence separate from the version used for source verification.
    occurrence: str = field(default="", repr=False, kw_only=True)

    def __post_init__(self) -> None:
        # Opaque, non-secret IDs only. Never encode a path or a locator as identity.
        if self.occurrence != "" and (self.provider_id != "netease" or self.scope
                                      or not isinstance(self.occurrence, str)
                                      or not re.fullmatch(r"[0-9a-f]{32}", self.occurrence)):
            raise ValueError("Invalid public occurrence")
        if self.scope != "" and (self.provider_id != "netease" or not isinstance(self.scope, str)
                                 or not re.fullmatch(r"[0-9a-f]{64}", self.scope)):
            raise ValueError("Invalid session occurrence")
        if not valid_provider_id(self.provider_id):
            raise ValueError("Expected an opaque provider identifier")
        for part in (self.provider_item_id, self.recording_version):
            if not isinstance(part, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", part):
                raise ValueError("Expected an opaque provider identifier")

    @property
    def track_id(self) -> str:
        return f"provider:{self.provider_id}:{self.provider_item_id}"

    @property
    def queue_id(self) -> str:
        """Session queue identity includes the recording, unlike the catalog ID."""
        if self.scope:
            return f"provider:{self.provider_id}:private:{self.scope}"
        if self.occurrence:
            return f"provider:{self.provider_id}:playlist:{self.occurrence}"
        return f"{self.track_id}:{self.recording_version}"


@dataclass(frozen=True, slots=True)
class ResolveRequest:
    request_id: int
    target: ProviderRef
    source_generation: int | None
    intent_generation: int
    deadline_ms: int  # Monotonic clock in the requesting process.

    def __post_init__(self) -> None:
        if type(self.request_id) is not int or self.request_id < 1:
            raise ValueError("Invalid request ID")
        if self.source_generation is not None and (
            type(self.source_generation) is not int or self.source_generation < 1
        ):
            raise ValueError("Invalid source generation")
        if type(self.intent_generation) is not int or self.intent_generation < 0:
            raise ValueError("Invalid transport intent")
        if type(self.deadline_ms) is not int or self.deadline_ms <= 0:
            raise ValueError("Invalid request deadline")


@dataclass(frozen=True, slots=True)
class StreamLease:
    """Ephemeral, never serialized. Actual version must match the request."""

    source: ProviderRef
    expires_ms: int
    url: str = field(repr=False)

    def __post_init__(self) -> None:
        if type(self.expires_ms) is not int or self.expires_ms <= 0:
            raise ValueError("Invalid stream expiration")


@dataclass(frozen=True, slots=True)
class ResolveReply:
    request: ResolveRequest
    result: StreamLease | ResolutionError
