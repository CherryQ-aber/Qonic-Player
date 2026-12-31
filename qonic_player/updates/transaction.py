"""Durable desktop handoff. All directory names are derived from the local executable."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import os
import re
import secrets
import time

from qonic_extension_api import _host as host
from . import UpdateError
from .bundle import identity, verify_tree, discard
from .helper import launch, runner
from .manifest import DIGEST, upgrade
from .storage import digest, directory, exclusive, exists, load, read, remove, write

ACTIVE = {"waiting", "switching", "trial", "restoring"}
FINISHED = {"installed", "restored", "stopped"}
PENDING = "上次更新未完成，请完全退出播放器后运行旁边更新目录中 helper 下的 QonicUpdater.exe。"
BUSY = "正在更新 Qonic Player，请等待本次更新完成。"


def journal(paths):
    if not exists(paths.journal):
        return {}
    data = load(paths.journal, 4096)
    if (type(data.get("state")) is not str or data["state"] not in ACTIVE | FINISHED
            or data.get("dataEpoch") != host.DATA_EPOCH
            or not all(type(data.get(k)) is str and DIGEST.fullmatch(data[k]) for k in ("old", "new", "token"))
            or data["old"] == data["new"]):
        raise UpdateError(PENDING)
    return data


def mark(paths, tx, state, reason=""):
    updated = dict(tx, state=state, reason=reason)
    write(paths.journal, updated)
    tx.update(updated)


@contextmanager
def locked(paths):
    """Serialize both the profile and installation, even across Windows sessions."""
    paths.init()
    paths.init(cache=True, create=True)
    with ExitStack() as stack:
        stack.enter_context(exclusive(paths.profile / "updates/install.lock"))
        stack.enter_context(exclusive(paths.work / "operation.lock"))
        yield


def retire(paths, poll):
    """Retain exactly one rollback tree until the user starts the next download."""
    tx = journal(paths)
    if not tx:
        if exists(paths.prior, folder=True):
            raise UpdateError(PENDING)
        return
    if tx["state"] in ACTIVE:
        raise UpdateError(PENDING)
    if tx["state"] == "installed":
        if digest(paths.home / "files.json") != tx["new"]:
            raise UpdateError(PENDING)
        if exists(paths.prior, folder=True):
            runner(paths, tx["old"], retire=True)
            discard(paths.prior, tx["old"], poll)
    elif digest(paths.home / "files.json") != tx["old"] or exists(paths.prior, folder=True):
        raise UpdateError(PENDING)
    remove(paths.journal)
    remove(paths.work / "decision.json")
    remove(paths.work / "started.json")


def candidate(paths, source, old):
    data = identity(paths.home, current=True)
    if digest(paths.home / "files.json") != old:
        raise UpdateError("当前安装已变化，请重新检查更新。")
    raw = read(paths.cache / "offer.json")
    return upgrade(raw, source, data, old)


def handoff(paths, source, old, poll):
    """Old process stays interactive until this exact helper signals readiness."""
    paths.init()
    paths.init(cache=True)
    release = candidate(paths, source, old)
    paths.space(release["package"], release["package"]["size"], staged=True)
    identity(paths.stage, release=release)
    runner(paths, old)
    poll()
    token = secrets.token_hex(32)
    helper = launch(paths.runner, "QonicUpdater.exe", QONIC_UPDATE_REQUEST=token,
                    QONIC_UPDATE_PARENT=str(os.getpid()), QONIC_UPDATE_OLD=old)
    for _ in range(150):
        poll()
        if helper.poll() is not None:
            break
        data = journal(paths)
        if data.get("token") == token and data["state"] == "waiting":
            return token
        time.sleep(.1)
    raise UpdateError("更新助手没有就绪，播放器会继续运行。请检查目录权限后重试。")


def decide(paths, token, approved, release):
    tx = journal(paths)
    if tx.get("token") != token or tx["state"] != "waiting":
        raise UpdateError("更新助手已停止，请稍后重试。")
    if approved and (tx["new"] != release["package"]["filesSha256"] or tx.get("version") != release["version"]):
        write(paths.work / "decision.json", {"token": token, "approved": False})
        raise UpdateError("待安装版本已变化，请重新检查更新。")
    write(paths.work / "decision.json", {"token": token, "approved": approved})


def _move(source, destination):
    directory(source)
    directory(destination.parent)
    if exists(destination, folder=True):
        raise UpdateError("目标目录已被占用。")
    for attempt in range(12):
        try:
            source.rename(destination)  # same Windows volume, no replacement
            return
        except PermissionError:
            if attempt == 11:
                raise
            time.sleep(.25)


def restore(paths, tx):
    """Call only after the old process and any failed trial have actually exited."""
    if tx["state"] not in ACTIVE or tx["dataEpoch"] != host.DATA_EPOCH:
        raise UpdateError(PENDING)
    if not exists(paths.prior, folder=True):
        verify_tree(paths.home, tx["old"], current=True)
        mark(paths, tx, "stopped", "unchanged")
        return
    verify_tree(paths.prior, tx["old"], current=True)
    mark(paths, tx, "restoring")
    if exists(paths.home, folder=True):
        # Never move an unrelated install, never overwrite a user directory.
        if digest(paths.home / "files.json") != tx["new"]:
            raise UpdateError(PENDING)
        identity(paths.home, release=None)
        _move(paths.home, paths.stage)
    _move(paths.prior, paths.home)
    mark(paths, tx, "restored", "startup")


def switch(paths, tx, release, start):
    """Recheck both complete trees after exit. Never modify a running directory."""
    paths.space(release["package"], release["package"]["size"], staged=True)
    verify_tree(paths.home, tx["old"], current=True)
    verify_tree(paths.stage, tx["new"], release=release)
    if exists(paths.prior, folder=True):
        raise UpdateError(PENDING)
    mark(paths, tx, "switching")
    _move(paths.home, paths.prior)
    _move(paths.stage, paths.home)
    mark(paths, tx, "trial")
    return start(paths, tx)


def finish(paths, tx):
    mark(paths, tx, "installed")
    try:
        from .registration import sync
        sync(paths, tx)
    except (KeyError, OSError, TypeError, ValueError):
        # The new player is running. Never roll it back because the shell is busy.
        mark(paths, tx, "installed", "registration")
    # No prior program or profile data is cleaned on success.
    try:
        paths.init(cache=True)
        for name in ("package.part", "progress.json", "offer.json"):
            remove(paths.cache / name)
    except (OSError, UpdateError):
        pass


def before_start(paths, token):
    """Run before Qt or any database access. A live helper alone may start the trial."""
    profile_lock = paths.profile / "updates/install.lock"
    if not token and exists(profile_lock):
        with exclusive(profile_lock):
            pass
    if not exists(paths.journal):
        if token:
            raise UpdateError(PENDING)
        return {}
    paths.init()
    tx = journal(paths)
    if token:
        if (tx["state"] != "trial" or token != tx["token"]
                or digest(paths.home / "files.json") != tx["new"]):
            raise UpdateError(BUSY)
        identity(paths.home, current=True)
        return tx
    if tx["state"] not in ACTIVE:
        return {}
    with locked(paths):
        tx = journal(paths)
        installed = digest(paths.home / "files.json")
        if installed == tx["old"] and not exists(paths.prior, folder=True):
            identity(paths.home, current=True)
            mark(paths, tx, "stopped", "interrupted")
            return {}
        if (installed == tx["new"] and tx["state"] in ("switching", "trial")
                and exists(paths.prior, folder=True)):
            verify_tree(paths.home, tx["new"], current=True)
            return tx  # the helper died after switching, retry health confirmation
        raise UpdateError(PENDING)


def startup_complete(paths, tx, token):
    if not tx:
        return
    if token:
        write(paths.work / "started.json", {"token": token, "pid": os.getpid(),
                                          "version": host.VERSION, "manifest": tx["new"]})
    else:
        with locked(paths):
            if journal(paths) == tx:
                finish(paths, tx)
