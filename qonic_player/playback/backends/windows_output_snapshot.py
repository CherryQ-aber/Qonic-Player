"""Read-only MMDevice comparison for redundant Windows audio notifications.

Qt 6.12.1 can signal audioOutputsChanged on every stream transition. Rebuilding
the Qt device list each time retains endpoint handles. Never skip a refresh
if the native state cannot be compared to the last successful Qt enumeration.
"""
from contextlib import contextmanager
import ctypes as c
from functools import cache
from uuid import UUID


_ENUMERATOR = UUID("bcde0395-e52f-467c-8e3d-c4579291692e").bytes_le
_INTERFACE = UUID("a95664d2-9614-4f35-a746-de8db63617e6").bytes_le
_FRIENDLY = UUID("a45c254e-df1c-4efd-8020-67d146a850e0").bytes_le + (14).to_bytes(4, "little")
_FORMAT = UUID("f19f064d-082c-4e27-bc73-6882a1bb8e4c").bytes_le + bytes(4)


class _Blob(c.Structure):
    _fields_ = [("size", c.c_uint32), ("data", c.c_void_p)]


class _Value(c.Union):
    _fields_ = [("text", c.c_wchar_p), ("blob", _Blob)]


class _Variant(c.Structure):
    _fields_ = [("vt", c.c_uint16), ("reserved", c.c_uint16 * 3), ("value", _Value)]


def _call(obj, slot, *args):
    # COM vtable slots from mmdeviceapi.h and propsys.h, including IUnknown.
    if not obj:
        raise ValueError("missing COM interface")
    table = c.cast(obj, c.POINTER(c.POINTER(c.c_void_p))).contents
    method = c.WINFUNCTYPE(c.c_long, c.c_void_p, *map(type, args))(table[slot])
    result = method(obj, *args)
    if slot != 2 and result < 0:
        raise OSError(result, "MMDevice query failed")


@contextmanager
def _interface():
    obj = c.c_void_p()
    try:
        yield obj
    finally:
        if obj.value:
            _call(obj, 2)  # IUnknown::Release


def _id(device, ole):
    value = c.c_void_p()
    _call(device, 5, c.pointer(value))  # IMMDevice::GetId
    try:
        if not value:
            raise ValueError("missing device identifier")
        return c.wstring_at(value).encode("utf8").hex()
    finally:
        ole.CoTaskMemFree(value)


def _property(store, key, ole):
    variant = _Variant()
    try:
        _call(store, 5, c.c_char_p(key), c.pointer(variant))  # IPropertyStore::GetValue
        if key == _FRIENDLY and variant.vt == 31:  # VT_LPWSTR
            if variant.value.text:
                return variant.value.text
        if key == _FORMAT and variant.vt == 65 and variant.value.blob.data:  # VT_BLOB
            return c.string_at(variant.value.blob.data, variant.value.blob.size)
        raise ValueError("unknown endpoint property")
    finally:
        ole.PropVariantClear(c.byref(variant))


@cache
def _ole32():
    ole = c.WinDLL("ole32")
    ole.CoCreateInstance.argtypes = (c.c_void_p, c.c_void_p, c.c_uint32, c.c_void_p, c.c_void_p)
    ole.CoTaskMemFree.argtypes = (c.c_void_p,)
    ole.CoTaskMemFree.restype = None
    ole.PropVariantClear.argtypes = (c.c_void_p,)
    return ole


def snapshot():
    """Query active render endpoints and the multimedia default on Qt's COM thread."""
    try:
        ole = _ole32()
        with _interface() as enum, _interface() as collection, _interface() as default:
            if ole.CoCreateInstance(_ENUMERATOR, None, 1, _INTERFACE, c.byref(enum)) < 0 or not enum:
                return None
            # IMMDeviceEnumerator::EnumAudioEndpoints and GetDefaultAudioEndpoint.
            _call(enum, 3, c.c_int(0), c.c_ulong(1), c.pointer(collection))
            _call(enum, 4, c.c_int(0), c.c_int(1), c.pointer(default))
            count = c.c_uint()
            _call(collection, 3, c.pointer(count))
            endpoints = {}
            for index in range(count.value):
                with _interface() as device, _interface() as store:
                    _call(collection, 4, c.c_uint(index), c.pointer(device))
                    _call(device, 4, c.c_ulong(0), c.pointer(store))  # STGM_READ
                    endpoints[_id(device, ole)] = (_property(store, _FRIENDLY, ole),
                                                  _property(store, _FORMAT, ole))
            current = _id(default, ole)
            if current in endpoints and len(endpoints) == count.value:
                return current, endpoints
    except (AttributeError, OSError, ValueError):
        pass
    return None
