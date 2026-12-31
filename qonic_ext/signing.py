"""Windows-only opt-in developer signing. Private key files are current-user DPAPI blobs."""
from __future__ import annotations

from base64 import b64encode
from contextlib import contextmanager
import ctypes as c
from hashlib import sha256
from pathlib import Path

from qonic_extension_api._publisher import ALGORITHM, SignatureError, checked, fingerprint, provider

MAGIC = b"Qonic Publisher Key 1\n"


class _Blob(c.Structure):
    _fields_ = (("length", c.c_uint32), ("data", c.c_void_p))


def _dpapi(data: bytes, *, protect: bool) -> bytes:
    crypt = c.WinDLL("crypt32.dll", winmode=0x800)
    free = c.WinDLL("kernel32.dll", winmode=0x800).LocalFree
    routine = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    before = _Blob(len(data), c.cast(c.c_char_p(data), c.c_void_p))
    after = _Blob()
    # CRYPTPROTECT_UI_FORBIDDEN, current Windows user, no roaming plaintext file.
    if not routine(c.byref(before), None, None, None, None, 1, c.byref(after)):
        raise SignatureError("当前 Windows 用户无法保护或解锁发布者密钥")
    try:
        return c.string_at(after.data, after.length)
    finally:
        c.memset(after.data, 0, after.length)
        free(c.c_void_p(after.data))


def _export(dll, key, private=False) -> bytes:
    name, size = ("ECCPRIVATEBLOB", 104) if private else ("ECCPUBLICBLOB", 72)
    blob = c.create_string_buffer(size)
    written = c.c_uint32()
    try:
        checked(dll.BCryptExportKey(key, None, name, blob, size, c.byref(written), 0))
        if written.value != size:
            raise SignatureError("签名密钥长度不符合 P-256")
        return blob.raw if private else b"\x04" + blob.raw[8:]
    finally:
        c.memset(blob, 0, size)


def _outside_repo(path: Path):
    if path.suffix.lower() != ".qonickey" or any(
            (p / ".git").exists() or (p / "manifest.json").is_file() for p in path.resolve().parents):
        raise SignatureError("密钥请存放在仓库和扩展目录以外，使用 .qonickey 后缀")


def generate(path: Path) -> str:
    _outside_repo(path)
    with provider() as (dll, handle, key):
        checked(dll.BCryptGenerateKeyPair(handle, c.byref(key), 256, 0))
        checked(dll.BCryptFinalizeKeyPair(key, 0))
        sealed = _dpapi(_export(dll, key, True), protect=True)
        with path.open("xb") as stream:
            stream.write(MAGIC + sealed)
        return fingerprint(_export(dll, key))


@contextmanager
def signer(path: Path):
    _outside_repo(path)
    with path.open("rb") as stream:
        data = stream.read(4097)
    if len(data) > 4096 or not data.startswith(MAGIC):
        raise SignatureError("需要由 keygen 生成的 Windows 发布者密钥")
    with provider() as (dll, handle, key):
        blob = _dpapi(data[len(MAGIC):], protect=False)
        checked(dll.BCryptImportKeyPair(handle, None, "ECCPRIVATEBLOB", c.byref(key), blob, len(blob), 0))
        del blob
        yield signing_pair(dll, key)


def signing_pair(dll, key):
    """Use only while the caller owns the live CNG handle."""
    public = _export(dll, key)

    def sign(integrity: bytes):
        signature = c.create_string_buffer(64)
        size = c.c_uint32()
        checked(dll.BCryptSignHash(key, None, sha256(integrity).digest(), 32, signature, 64, c.byref(size), 0))
        if size.value != 64:
            raise SignatureError("签名长度异常")
        return dict(algorithm=ALGORITHM, publicKey=b64encode(public).decode("ascii"),
                    signature=b64encode(signature.raw).decode("ascii"))

    return fingerprint(public), sign
