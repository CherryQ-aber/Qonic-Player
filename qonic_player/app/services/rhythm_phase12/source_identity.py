"""Handle-based audio identity for cache verification and Qt delivery.

Windows path stat and fstat do not necessarily expose the same timestamps.
Use Win32 file ID and change/write times for both handle observations.
The token is process-local evidence, never a persisted cache key or file lock.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

if os.name == "nt":
    import ctypes
    from ctypes import wintypes
    import msvcrt

    class _FileBasicInfo(ctypes.Structure):
        _fields_ = [(name, ctypes.c_int64) for name in
                    ("creation", "access", "write", "change")] + [
                        ("attributes", wintypes.DWORD)]

    class _FileIdInfo(ctypes.Structure):
        _fields_ = [("volume", ctypes.c_uint64),
                    ("file_id", ctypes.c_ubyte * 16)]

    _get_info = ctypes.WinDLL("kernel32", use_last_error=True).GetFileInformationByHandleEx
    _get_info.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    _get_info.restype = wintypes.BOOL

    def _query(handle, kind, record):
        if not _get_info(handle, kind, ctypes.byref(record), ctypes.sizeof(record)):
            raise ctypes.WinError(ctypes.get_last_error())
        return record

    def _handle_signature(source):
        handle = msvcrt.get_osfhandle(source.fileno())
        basic = _query(handle, 0, _FileBasicInfo())  # FileBasicInfo
        identity = _query(handle, 18, _FileIdInfo())  # FileIdInfo
        size = os.fstat(source.fileno()).st_size
        if not basic.change or not any(identity.file_id):
            raise OSError("Filesystem does not supply a usable file identity/change time")
        return ("win32", identity.volume, bytes(identity.file_id),
                size, basic.write, basic.change)
else:
    def _handle_signature(source):
        stat = os.fstat(source.fileno())
        return ("posix", stat.st_dev, stat.st_ino, stat.st_size,
                stat.st_mtime_ns, stat.st_ctime_ns)


def probe_source(path: str | Path):
    """Short metadata-only probe; no content read. Return None on failure."""
    try:
        with Path(path).open("rb") as source:
            return _handle_signature(source)
    except OSError:
        return None


def verify_source(path: str | Path, expected_sha256: str, expected_size: int):
    """Return the verified handle token, or None if hash/identity changes."""
    try:
        with Path(path).open("rb") as source:
            before = _handle_signature(source)
            if before[3] != expected_size:
                return None
            digest = hashlib.file_digest(source, "sha256").hexdigest()
            after = _handle_signature(source)
        # Reopen by pathname, using the same handle-based method on all OSes.
        # Do not compare Windows fstat timestamps to a pathname stat.
        if digest == expected_sha256 and before == after == probe_source(path):
            return after
    except OSError:
        pass
    return None


def delivery_matches(path: str | Path, token) -> bool:
    """Recheck the worker's verified file immediately before Qt activation."""
    return token is not None and probe_source(path) == token
