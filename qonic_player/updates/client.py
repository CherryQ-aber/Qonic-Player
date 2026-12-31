"""Blocking operations, always dispatched by the desktop's single background worker."""
from __future__ import annotations

from . import UpdateError
from .bundle import discard, identity, unpack, verify_tree
from .helper import runner
from .manifest import compare, upgrade, verified
from .storage import digest, exists, ordinary, read, remove, write
from .transaction import handoff, locked, retire
from .transport import download, fetch


class Client:
    def __init__(self, paths, source):
        self.paths = paths
        self.source = source
        self.old = ""

    def current(self):
        current = identity(self.paths.home, current=True)
        actual = digest(self.paths.home / "files.json")
        if self.old and actual != self.old:
            raise UpdateError("当前安装已变化，请重新启动播放器。")
        self.old = actual
        return current

    def check(self):
        raw = fetch(self.source)
        release = verified(raw, self.source)
        result = compare(release, self.current(), self.old)
        return result, raw, release

    def saved(self):
        paths = self.paths
        if not exists(paths.cache / "offer.json"):
            return None
        paths.init(cache=True)
        raw = read(paths.cache / "offer.json")
        offer = upgrade(raw, self.source, self.current(), self.old)
        part = paths.cache / "package.part"
        received = ordinary(part).st_size if exists(part) else 0
        return raw, offer, min(received, offer["package"]["size"])

    def _clear(self):
        paths = self.paths
        offer = paths.cache / "offer.json"
        if exists(offer):
            release = verified(read(offer), self.source)
            discard(paths.stage, release["package"]["filesSha256"])
            remove(paths.work / ("member-" + release["package"]["sha256"] + ".tmp"))
            for name in ("progress.json", "package.part", "offer.json"):
                remove(paths.cache / name)
        elif (exists(paths.stage, folder=True) or exists(paths.cache / "package.part")
              or exists(paths.cache / "progress.json")):
            raise UpdateError("暂存文件来源不明，已保留。请检查更新目录。")

    def cancel(self):
        paths = self.paths
        if not exists(paths.cache / "offer.json"):
            return
        with locked(paths):
            self._clear()
            if not exists(paths.prior, folder=True) and exists(paths.runner, folder=True):
                runner(paths, self.old, retire=True)

    def prepare(self, raw, poll, notify):
        paths = self.paths
        release = upgrade(raw, self.source, self.current(), self.old)
        package = release["package"]
        paths.init(create=True)
        with locked(paths):
            poll()
            retire(paths, poll)
            offer = paths.cache / "offer.json"
            if not exists(offer) or read(offer) != raw:
                self._clear()
                write(offer, raw)
            if exists(paths.stage, folder=True):
                notify("verifying", 0, 0)
                try:
                    verify_tree(paths.stage, package["filesSha256"], poll, release=release)
                except UpdateError:
                    discard(paths.stage, package["filesSha256"], poll)
            if not exists(paths.stage, folder=True):
                part = download(paths, self.source, package, poll,
                                lambda n, speed: notify("downloading", n, speed))
                poll()
                notify("verifying", package["size"], 0)
                try:
                    unpack(paths, part, release, poll, lambda done, total: notify("unpacking", done, total))
                except UpdateError:
                    for name in ("progress.json", "package.part"):
                        remove(paths.cache / name)
                    raise
            poll()
            notify("preparing", package["size"], 0)
            paths.space(package, package["size"], staged=True)
            verify_tree(paths.home, self.old, poll, current=True)
            runner(paths, self.old, install=True)
            return release

    def restart(self, poll):
        return handoff(self.paths, self.source, self.old, poll)
