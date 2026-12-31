"""Runtime payload validation. Static declarations are shared with the offline SDK."""
from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from qonic_extension_api import DisplayItem, ErrorCode, Field, SDKError
from qonic_extension_api._declarations import Contracts, Requirement, parse_contracts

__all__ = ("Contracts", "Requirement", "parse_contracts", "snapshot_fields", "validate")


def snapshot_fields(source: Mapping, limit: int, error: ErrorCode) -> dict:
    """A read-only view can still change. Bound the copy itself, outside the router lock."""
    if type(source) not in (dict, MappingProxyType):
        raise SDKError(error)
    data = {}
    try:
        for key in source:
            if len(data) >= limit or type(key) is not str or len(key) > 32 or key in data:
                raise ValueError
            data[key] = source[key]
    except Exception:
        raise SDKError(error) from None
    return data


def validate(shape: tuple[Field, ...], payload: Mapping) -> dict:
    """Reject objects, free text, nested data, bool-as-int and non-exact field sets."""
    data = snapshot_fields(payload, len(shape), ErrorCode.INVALID_PAYLOAD)
    if len(data) != len(shape):
        raise SDKError(ErrorCode.INVALID_PAYLOAD)
    for field in shape:
        value = data.get(field.name)
        if not field.accepts(value):
            raise SDKError(ErrorCode.INVALID_PAYLOAD)
        if field.kind == "display_page":
            data[field.name] = tuple(DisplayItem(v.item, v.caption, v.art, v.owned, v.masked) for v in value)
    return data
