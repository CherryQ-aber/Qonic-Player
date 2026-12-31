"""Compiled release policy. No registry, environment or manifest can add an origin."""
from __future__ import annotations

from dataclasses import dataclass
import re
from urllib.parse import urlsplit

from . import UpdateError


def _url(url: str):
    if (type(url) is not str or len(url) > 4096 or not re.fullmatch(r"[!-~]+", url)
            or "\\" in url or "#" in url):
        raise UpdateError("更新地址格式异常。")
    try:
        value = urlsplit(url)
    except ValueError:
        raise UpdateError("更新地址解析失败。") from None
    if (value.scheme != "https" or not re.fullmatch(r"[a-z0-9.-]+", value.netloc)
            or not re.fullmatch(r"/[a-zA-Z0-9/_.+~-]+", value.path)
            or any(s in (".", "..", "") for s in value.path[1:].split("/"))):
        raise UpdateError("更新地址需要使用可信的 HTTPS 路径。")
    return value


@dataclass(frozen=True)
class Source:
    manifest: str
    publisher: str
    # Exact host and directory, including the final '/'. Only redirects may use a CDN.
    assets: tuple[tuple[str, str], ...]
    redirects: tuple[tuple[str, str], ...] = ()

    def check(self, url: str, kind: str) -> None:
        parsed = _url(url)
        if kind == "manifest" and url == self.manifest and "?" not in url:
            return
        rules = self.assets + self.redirects if kind == "redirect" else self.assets
        if (kind not in ("asset", "redirect") or (kind == "asset" and "?" in url)
                or not any(parsed.netloc == host and prefix.endswith("/") and parsed.path.startswith(prefix)
                           for host, prefix in rules)):
            raise UpdateError("更新地址或跳转目标不在可信发行范围内。")

    def connect(self, parsed):
        from http.client import HTTPSConnection
        return HTTPSConnection(parsed.netloc, timeout=12)


# Public route only. The numeric asset namespace and the independent update
# publisher must be bound together after the release owner approves them.
REPOSITORY = "CherryQ-aber/Qonic-Player"
RELEASES = f"https://github.com/{REPOSITORY}/releases"
INDEX = RELEASES + "/latest/download/update.json"
REPOSITORY_ID = None
PUBLISHER = None


def package_url(version):
    return f"{RELEASES}/download/v{version}/QonicPlayer-{version}-win-x64.zip"


@dataclass(frozen=True)
class GitHubRelease(Source):
    def check(self, url, kind):
        super().check(url, kind)
        if kind == "manifest":
            return
        parsed = _url(url)
        if parsed.netloc == "github.com":
            tail = parsed.path.removeprefix(self.assets[0][1])
            version = r"v(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})"
            match = re.fullmatch(version + r"/(update\.json|QonicPlayer-\1\.\2\.\3-win-x64\.zip)", tail)
            if match and "?" not in url and (kind == "redirect" or match[4] != "update.json"):
                return
        elif (kind == "redirect" and parsed.query and
              re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",
                           parsed.path.removeprefix(self.redirects[0][1]))):
            return
        raise UpdateError("文件不属于当前发行渠道。")

    def check_release(self, version, url):
        if url != package_url(version):
            raise UpdateError("更新版本与发行文件名不匹配。")


def github_source(repository_id, publisher):
    if repository_id is None and publisher is None:
        return None
    if (type(repository_id) is not int or repository_id <= 0 or type(publisher) is not str
            or not re.fullmatch(r"[0-9a-f]{64}", publisher) or len(set(publisher)) == 1):
        raise UpdateError("请同时核对公开仓库编号和桌面发布者指纹。")
    return GitHubRelease(INDEX, publisher, (("github.com", f"/{REPOSITORY}/releases/download/"),),
                         (("release-assets.githubusercontent.com",
                           f"/github-production-release-asset/{repository_id}/"),))


SOURCE = github_source(REPOSITORY_ID, PUBLISHER)
