"""Windowed updater entry. Only the detached, verified helper directory runs a switch."""
from __future__ import annotations

from contextlib import contextmanager
import ctypes as c
import os
from pathlib import Path
import re
import time

from qonic_extension_api import _host as host
from qonic_player.updates import UpdateError, trust
from qonic_player.updates.helper import launch, runner
from qonic_player.updates.storage import Locations, SUFFIX, exists, load, remove
from qonic_player.updates.transaction import (
    ACTIVE, PENDING, candidate, finish, journal, locked, mark, restore, switch,
)


@contextmanager
def _player(exe, pid):
    """Pin this invocation's process object before authorizing shutdown, never poll by name."""
    kernel = c.WinDLL("kernel32", use_last_error=True, winmode=0x800)
    kernel.OpenProcess.restype = c.c_void_p
    handle = c.c_void_p(kernel.OpenProcess(0x100000 | 0x1000, False, pid))
    if not handle:
        raise UpdateError("无法等待播放器退出。")
    try:
        image = c.create_unicode_buffer(32768)
        length = c.c_ulong(len(image))
        if (not kernel.QueryFullProcessImageNameW(handle, 0, image, c.byref(length))
                or Path(image.value).resolve() != exe):
            raise UpdateError("播放器安装位置不匹配。")
        yield lambda ms: kernel.WaitForSingleObject(handle, ms) == 0
    finally:
        kernel.CloseHandle(handle)


def _notice(stop):
    """Small, non-modal status while both player windows are closed. Needs no Qt runtime."""
    from ctypes import wintypes as w
    user = c.WinDLL("user32", winmode=0x800)
    user.CreateWindowExW.restype = w.HWND
    user.DestroyWindow.argtypes = [w.HWND]
    x, y = user.GetSystemMetrics(0) // 2, user.GetSystemMetrics(1) // 2
    text = "Qonic Player   正在验证并切换版本，完成后会重新打开播放器…"
    window = user.CreateWindowExW(0x08000080, "STATIC", text, 0x90800201,
                                  x - 242, y - 32, 484, 64, None, None, None, None)
    if window:
        try:
            msg = w.MSG()
            while not stop.wait(.08):
                while user.PeekMessageW(c.byref(msg), None, 0, 0, 1):
                    user.DispatchMessageW(c.byref(msg))
        finally:
            user.DestroyWindow(window)


def _trial(paths, tx):
    child = launch(paths.home, "QonicPlayer.exe", QONIC_UPDATE_TRIAL=tx["token"])
    signal = paths.work / "started.json"
    expected = {"token": tx["token"], "pid": child.pid, "version": tx["version"], "manifest": tx["new"]}
    for _ in range(900):
        if child.poll() is not None:
            return False
        try:
            if exists(signal) and load(signal, 4096) == expected:
                time.sleep(1)
                return child.poll() is None
        except (OSError, UpdateError):
            pass
        time.sleep(.1)
    return None if child.poll() is None else False


def install(paths, token, pid, old):
    if not re.fullmatch("[0-9a-f]{64}", token) or journal(paths).get("state") in ACTIVE:
        raise UpdateError(PENDING)
    if exists(paths.prior, folder=True):
        raise UpdateError(PENDING)
    with _player(paths.home / "QonicPlayer.exe", pid) as exited:
        release = candidate(paths, trust.SOURCE, old)
        runner(paths, old)
        tx = dict(token=token, old=old, new=release["package"]["filesSha256"],
                  version=release["version"], dataEpoch=host.DATA_EPOCH)
        choice = paths.work / "decision.json"
        remove(choice)
        remove(paths.work / "started.json")
        mark(paths, tx, "waiting")
        for _ in range(450):
            if exited(0) and not exists(choice):
                mark(paths, tx, "stopped", "cancelled")
                return
            if exists(choice):
                if load(choice, 4096) != {"token": token, "approved": True}:
                    mark(paths, tx, "stopped", "cancelled")
                    return
                break
            time.sleep(.1)
        else:
            mark(paths, tx, "stopped", "cancelled")
            return
        if not exited(60000):
            mark(paths, tx, "stopped", "timeout")
            return

    from threading import Event, Thread
    done = Event()
    notice = Thread(target=_notice, args=(done,), daemon=True)
    notice.start()
    try:
        return _apply(paths, tx, old)
    finally:
        done.set()
        notice.join(.5)


def _apply(paths, tx, old):
    try:
        release = candidate(paths, trust.SOURCE, old)
        if tx["new"] != release["package"]["filesSha256"]:
            raise UpdateError(PENDING)
        result = switch(paths, tx, release, _trial)
    except (OSError, UpdateError):
        # A running trial is never rolled back on timeout or a failed confirmation write.
        result = False
    if result is True:
        finish(paths, tx)
    elif result is False:
        restore(paths, tx)
        return True
    # None: live trial with no receipt. Keep the journal and both trees for next start.


def main():
    root = Path(__file__).resolve().parents[3]
    work = root.parent
    token = os.environ.pop("QONIC_UPDATE_REQUEST", "")
    try:
        if root.name != "helper" or not work.name.endswith(SUFFIX):
            raise UpdateError("请从播放器的「关于 Qonic」检查更新。")
        home = work.with_name(work.name.removesuffix(SUFFIX))
        profile = (Path(os.environ["LOCALAPPDATA"]) / "CherryQ Studio/Qonic Player Desktop").resolve()
        paths = Locations(home, profile)
        os.chdir(root)
        with locked(paths):
            if token:
                restart = install(paths, token, int(os.environ.pop("QONIC_UPDATE_PARENT")), os.environ.pop("QONIC_UPDATE_OLD"))
            else:
                tx = journal(paths)
                if tx.get("state") not in ACTIVE:
                    raise UpdateError("没有需要恢复的更新，请从原来的快捷方式启动播放器。")
                restore(paths, tx)
        if token:
            if restart:
                launch(paths.home, "QonicPlayer.exe")
            return 0
        message = "已恢复上一版。请从原来的快捷方式启动 Qonic Player。"
        result = 0
    except (OSError, KeyError, ValueError) as exc:
        message = str(exc) if isinstance(exc, UpdateError) else PENDING
        result = 1
    if not token:
        c.windll.user32.MessageBoxW(None, message, "Qonic Player", 0x30 if result else 0x40)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
