"""Per-user Inno ownership. Only a successfully confirmed installed update may refresh it."""
from __future__ import annotations

from hashlib import sha256
import os
from pathlib import Path

from . import UpdateError
from .bundle import MAX_INVENTORY, inventory, identity
from .manifest import DIGEST
from .storage import directory, digest, exists, read

PRODUCT_ID = "CherryQStudio.QonicPlayer.Desktop"
UNINSTALL = "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + PRODUCT_ID + "_is1"


def ledger(app, expected):
    """Only paths validated by the desktop format may be proposed for removal."""
    entries, _, _ = inventory(read(app / "files.json", MAX_INVENTORY), expected)
    pairs = {name: data["sha256"] for name, data in entries.items()}
    pairs["files.json"] = expected
    return pairs


def encode(pairs):
    # ASCII relative paths in reverse order allow the uninstaller to remove empty parents.
    return "".join(f"{pairs[name]}  {name}\r\n" for name in sorted(pairs)).encode("ascii")


def ownership(app, expected):
    return encode({"Player/" + name: value for name, value in ledger(app, expected).items()})


def refreshed(paths, tx):
    """Include the retained rollback tree and only the known helper/control files."""
    from .helper import RUNTIME
    old = ledger(paths.prior, tx["old"])
    new = ledger(paths.home, tx["new"])
    pairs = {"Player/" + name: value for name, value in new.items()}
    prefix = "Player.qonic-update/"
    pairs.update({prefix + "previous/" + name: value for name, value in old.items()})
    for name in RUNTIME:
        if name in old:
            pairs[prefix + "helper/" + name] = old[name]
    for name in ("owner.json", "transaction.json", "decision.json", "started.json", "operation.lock"):
        path = paths.work / name
        if not exists(path):
            continue
        if name == "operation.lock":
            # The helper still owns byte zero. Reading it on Windows raises a lock violation.
            if path.stat().st_size == 0:
                pairs[prefix + name] = sha256(b"").hexdigest()
        else:
            pairs[prefix + name] = digest(path)
    return encode(pairs)


def sync(paths, tx):
    """Portable copies, even beside an installation, must not take over its registration."""
    if os.name != "nt" or paths.home.name != "Player" or tx.get("state") != "installed":
        return
    import winreg
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL, 0,
                             winreg.KEY_READ | winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY)
    except FileNotFoundError:
        return
    with key:
        root = paths.home.parent
        if Path(winreg.QueryValueEx(key, "InstallLocation")[0]) != root:
            return
        info = identity(paths.home)
        if info["version"] != tx["version"]:
            raise UpdateError("新版本与安装记录不匹配。")
        folder = directory(root / "Maintenance")
        prior = winreg.QueryValueEx(key, "QonicIndex")[0]
        if not DIGEST.fullmatch(prior) or digest(folder / (prior + ".lst")) != prior:
            raise UpdateError("安装记录已改变，已保留原有文件。")
        raw = refreshed(paths, tx)
        name = sha256(raw).hexdigest()
        index = folder / (name + ".lst")
        if not exists(index):
            with index.open("xb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
        if digest(index) != name:
            raise UpdateError("无法确认安装记录。")
        winreg.SetValueEx(key, "QonicIndex", 0, winreg.REG_SZ, name)
        winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, tx["version"])
        major, minor, _ = map(int, tx["version"].split("."))
        for field, value in (("MajorVersion", major), ("MinorVersion", minor),
                             ("VersionMajor", major), ("VersionMinor", minor)):
            winreg.SetValueEx(key, field, 0, winreg.REG_DWORD, value)
        if name != prior and digest(folder / (prior + ".lst")) == prior:
            (folder / (prior + ".lst")).unlink()
