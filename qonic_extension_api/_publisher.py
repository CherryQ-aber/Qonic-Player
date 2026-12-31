"""Optional ECDSA publisher verification via the Windows CNG provider. No private keys here."""
from __future__ import annotations

from base64 import b64decode
from contextlib import contextmanager
import ctypes as c
from hashlib import sha256
import os

ALGORITHM = "ECDSA-P256-SHA256"
PUBLIC = b"ECS1\x20\0\0\0"  # BCRYPT_ECDSA_PUBLIC_P256_MAGIC, cbKey = 32
HANDLE = c.c_void_p


class SignatureError(ValueError):
    pass


def checked(status):
    if status != 0:
        raise SignatureError("签名或发布者密钥无效，Windows CNG 校验未通过")


@contextmanager
def provider():
    if os.name != "nt":
        raise SignatureError("已签名扩展需要 Windows CNG，当前系统无法验证")
    try:
        dll = c.WinDLL("bcrypt.dll", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
    except OSError:
        raise SignatureError("无法使用 Windows CNG，已停止签名处理") from None
    handle = HANDLE()
    key = HANDLE()
    checked(dll.BCryptOpenAlgorithmProvider(c.byref(handle), "ECDSA_P256", None, 0))
    try:
        yield dll, handle, key
    finally:
        if key.value:
            dll.BCryptDestroyKey(key)
        dll.BCryptCloseAlgorithmProvider(handle, 0)


def fingerprint(public: bytes) -> str:
    return sha256(public).hexdigest()


def verify(envelope: dict, integrity: bytes, expected: str) -> None:
    """SEC1 uncompressed public key and IEEE P1363 signature over exact integrity bytes."""
    try:
        if (type(envelope) is not dict or envelope.keys() != {"algorithm", "publicKey", "signature"}
                or envelope["algorithm"] != ALGORITHM):
            raise ValueError
        public = b64decode(envelope["publicKey"], validate=True)
        signature = b64decode(envelope["signature"], validate=True)
        if (len(public) != 65 or public[:1] != b"\x04" or len(signature) != 64
                or fingerprint(public) != expected):
            raise ValueError
    except (ValueError, TypeError):
        raise SignatureError("signature.json 发布者指纹或签名格式无效") from None
    blob = PUBLIC + public[1:]
    with provider() as (dll, handle, key):
        checked(dll.BCryptImportKeyPair(handle, None, "ECCPUBLICBLOB", c.byref(key), blob, len(blob), 0))
        checked(dll.BCryptVerifySignature(key, None, sha256(integrity).digest(), 32, signature, 64, 0))
