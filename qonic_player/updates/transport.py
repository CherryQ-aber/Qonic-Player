"""One anonymous GET at a time. No browser cookies, credentials or automatic redirects."""
from __future__ import annotations

from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPException
import os
import re
import time
from urllib.parse import urljoin, urlsplit

from . import UpdateError
from .manifest import MAX_INDEX
from .storage import MIB, exists, load, ordinary, remove, write

BLOCK = 256 * 1024
ETAG = re.compile(r'"[!#-~]{0,240}"')
OFFLINE = "无法连接更新服务，请检查网络后重试。"
BROKEN = "下载中断，已保留进度。网络恢复后可以继续。"


@contextmanager
def request(source, url, kind, headers=None):
    source.check(url, kind)
    for _ in range(6):
        parsed = urlsplit(url)
        route = parsed.path + ("?" + parsed.query if parsed.query else "")
        conn = source.connect(parsed)
        try:
            conn.request("GET", route, headers={"Accept-Encoding": "identity", "Connection": "close",
                                               "User-Agent": "QonicDesktopUpdater", **(headers or {})})
            with conn.getresponse() as response:
                if response.status in (301, 302, 303, 307, 308):
                    location = response.getheader("Location")
                    if not location or not re.fullmatch("[!-~]{1,4096}", location):
                        raise UpdateError("更新地址跳转异常。")
                    try:
                        url = urljoin(url, location)
                    except ValueError:
                        raise UpdateError("更新地址跳转异常。") from None
                    source.check(url, "redirect")
                    continue
                if (response.getheader("Content-Encoding", "identity").lower() != "identity"
                        or response.getheader("Transfer-Encoding", "chunked").lower() != "chunked"
                        or response.getheader("Transfer-Encoding") and response.getheader("Content-Length")):
                    raise UpdateError("更新服务响应格式异常。")
                yield response
                return
        finally:
            conn.close()
    raise UpdateError("更新地址跳转次数过多。")


def fetch(source):
    try:
        with request(source, source.manifest, "manifest") as response:
            if response.status != 200:
                raise UpdateError(OFFLINE)
            start = time.monotonic()
            raw = bytearray()
            while len(raw) <= MAX_INDEX:
                if time.monotonic() - start > 30:
                    raise UpdateError(OFFLINE)
                block = response.read1(16384)
                if not block:
                    return bytes(raw)
                raw.extend(block)
            raise UpdateError("更新清单超出大小限制。")
    except (OSError, HTTPException):
        raise UpdateError(OFFLINE) from None


def _resume(part, record, package, poll):
    digest = sha256()
    if exists(part) and exists(record):
        try:
            data = load(record, 2048)
            size = data.get("bytes")
            tag = data.get("etag")
            if (data.get("package") == package["sha256"] and type(size) is int
                    and 0 < size <= ordinary(part).st_size <= package["size"]
                    and type(tag) is str and (size == package["size"] or ETAG.fullmatch(tag))):
                with part.open("rb") as f:
                    remaining = size
                    while remaining:
                        poll()
                        chunk = f.read(min(MIB, remaining))
                        if not chunk:
                            break
                        digest.update(chunk)
                        remaining -= len(chunk)
                if remaining == 0 and digest.hexdigest() == data.get("digest"):
                    return size, tag, digest
        except UpdateError:
            pass  # A damaged or unverifiable checkpoint never authorizes appending.
    return 0, "", sha256()


def _matches(response, offset, size, tag):
    return (response.status == 206 and response.getheader("ETag") == tag
            and response.getheader("Content-Range") == f"bytes {offset}-{size-1}/{size}"
            and response.getheader("Content-Length", str(size-offset)) == str(size-offset))


def download(paths, source, package, poll, progress):
    """Checkpoint only flushed bytes. Always hash the whole archive again before extraction."""
    part, record = paths.cache / "package.part", paths.cache / "progress.json"
    size = package["size"]
    offset, tag, digest = _resume(part, record, package, poll)
    paths.space(package, offset)
    if offset == size:
        progress(size, 0)
        return part
    for attempt in range(2):
        poll()
        headers = {"Range": f"bytes={offset}-", "If-Range": tag} if offset else {}
        try:
            with request(source, package["url"], "asset", headers) as response:
                if offset and response.status in (206, 412, 416):
                    if not _matches(response, offset, size, tag):
                        offset, tag, digest = 0, "", sha256()
                        continue
                elif response.status == 200:
                    if (response.getheader("Content-Range") is not None
                            or response.getheader("Content-Length", str(size)) != str(size)):
                        raise UpdateError("下载文件大小与清单不一致，请重新检查更新。")
                    offset, tag, digest = 0, response.getheader("ETag", ""), sha256()
                    if not ETAG.fullmatch(tag):
                        tag = ""
                else:
                    raise UpdateError(BROKEN if offset else OFFLINE)
                poll()
                if not offset:
                    remove(part)
                    remove(record)
                    paths.space(package)
                with part.open("r+b" if offset else "xb") as f:
                    f.seek(offset)
                    f.truncate()
                    previous = saved = offset
                    then = time.monotonic()

                    def checkpoint():
                        f.flush()
                        os.fsync(f.fileno())
                        write(record, dict(package=package["sha256"], bytes=offset,
                                           digest=digest.hexdigest(), etag=tag))

                    try:
                        progress(offset, 0)
                        while True:
                            poll()
                            chunk = response.read1(BLOCK)
                            if not chunk:
                                break
                            if offset + len(chunk) > size:
                                raise UpdateError("下载大小超出清单，已停止。")
                            f.write(chunk)
                            digest.update(chunk)
                            offset += len(chunk)
                            now = time.monotonic()
                            if now - then >= .20:
                                progress(offset, (offset - previous) / (now - then))
                                previous, then = offset, now
                            if offset - saved >= 32 * MIB:
                                checkpoint()
                                saved = offset
                    finally:
                        checkpoint()
                        progress(offset, 0)
                if offset != size:
                    raise UpdateError(BROKEN)
                return part
        except (HTTPException, ConnectionError, TimeoutError):
            raise UpdateError(BROKEN if offset else OFFLINE) from None
        except OSError as exc:
            if exc.errno == 28 or getattr(exc, "winerror", None) == 112:
                raise UpdateError("下载磁盘空间不足，请释放空间后继续。") from None
            raise UpdateError("网络或暂存文件读写失败，请检查连接和目录权限后重试。") from None
    raise UpdateError("无法确认远端文件，请重新下载。")
