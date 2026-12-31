"""Build one per-user Inno installer from the sealed Windows desktop, without a second runtime."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
from tempfile import mkdtemp

from qonic_extension_api import _host as host
from qonic_player.updates import bundle, registration
from qonic_player.updates.manifest import order
from qonic_player.updates.storage import directory
from .snapshot import build_root
from .inputs import HERE, sha
from .payload import icon
from .verify import verify_desktop
from .verify_transfer import checked_receipt


def artwork(folder):
    """Render installer artwork from the actual tray mark. No fonts or downloaded artwork."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen
    from PySide6.QtWidgets import QApplication
    from qonic_player.app.services.system_tray import create_qonic_icon

    app = QApplication.instance() or QApplication(["QonicSetup", "-platform", "offscreen"])
    icon(folder / "Qonic.ico")
    logo = create_qonic_icon()
    if not logo.pixmap(128).save(str(folder / "glyph.png")):
        raise OSError("Cannot export icon")
    image = QImage(492, 942, QImage.Format.Format_RGB32)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    fill = QLinearGradient(0, 0, 410, 942)
    fill.setColorAt(0, QColor("#111b2a"))
    fill.setColorAt(.78, QColor("#193442"))
    fill.setColorAt(1, QColor("#165357"))
    painter.fillRect(image.rect(), fill)
    painter.setPen(QPen(QColor("#529e98"), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for x in range(0, 505, 14):
        height = round(15 + 65 * (1 + math.sin(x * .021)) * (.4 + math.cos(x * .043) ** 2))
        painter.drawLine(x, 715 - height, x, 715 + height)
    painter.drawPixmap(134, 180, logo.pixmap(224))
    painter.end()
    if not image.save(str(folder / "cover.png")):
        raise OSError("Cannot export wizard background")


def compiler():
    tool = Path(os.environ.get("QONIC_ISCC", Path(os.environ["LOCALAPPDATA"]) /
                               "Programs/Inno Setup 6/ISCC.exe")).resolve(strict=True)
    if tool.name.lower() != "iscc.exe":
        raise ValueError("Set QONIC_ISCC to the installed Inno Setup compiler")
    return tool


def compile_setup(app, folder, version, windows, index):
    """Compile the current-user Windows installer for the checked program directory."""
    folder.mkdir(parents=True)
    assets = folder / "art"
    assets.mkdir()
    artwork(assets)
    localization = (HERE / "setup/ChineseSimplified.isl").read_text("utf-8-sig")
    localization = re.sub(r"(?m)^WelcomeLabel2=.*$", "WelcomeLabel2=欢迎使用 Qonic Player。", localization)
    (assets / "zhcn.isl").write_text(localization, "utf-8-sig")
    owned = assets / "files.lst"
    owned.write_bytes(index)
    # Budget for the longest retained path even without a machine-wide long-path policy.
    max_root = 80
    needed = 128 * 1024**2
    for path in app.rglob("*"):
        relative = path.relative_to(app).as_posix()
        length = max_root + len(("/Player.qonic-update/previous/" + relative).encode("utf-16le")) // 2
        if length > (247 if path.is_dir() else 259):
            raise ValueError(f"Path exceeds the Windows update budget: {relative}")
        if path.is_file():
            needed += path.stat().st_size
    order(version, "stable")
    name = f"QonicPlayer-{version}-Setup-x64"
    macros = dict(Payload=app, Assets=assets, Version=version, WinVer=windows, SetupName=name,
                  Index=sha(owned), NeedBytes=needed, SpaceMB=math.ceil(needed / 1024**2), MaxRoot=max_root)
    cmd = [compiler(), f"/O{folder}", *(f"/D{k}={v}" for k, v in macros.items()), HERE / "setup/qonic.iss"]
    process = subprocess.run(cmd, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    log = process.stdout + process.stderr
    (folder / "compiler.log").write_bytes(log)
    if process.returncode or b"Compiler engine version: Inno Setup 6.7.3" not in log:
        raise RuntimeError(log.decode("utf8", "replace")[-1700:])
    return folder / (name + ".exe")


def assemble(dist, receipt):
    from .snapshot import revision
    if dist.parent != build_root() / "dist":
        raise ValueError("Expected a sealed dist output")
    directory(dist)
    checked = checked_receipt(dist, receipt)
    app = dist / host.PRODUCT
    info = bundle.identity(app, current=True)
    recipe = revision(candidate=info["candidate"])
    if recipe != info["revision"]:
        raise ValueError("Source changed. Rebuild the desktop first.")
    expected = checked["Qonic Player/files.json"]
    verify_desktop(app, expected)
    bundle.verify_tree(app, expected, current=True)
    archive = f"QonicPlayer-{host.VERSION}-win-x64.zip"
    if archive not in checked:
        raise ValueError("Missing verified ZIP")
    folder = Path(mkdtemp(prefix="Setup-", dir=directory(build_root() / "build"))) / "package"
    binary = compile_setup(app, folder, host.VERSION, info["internal_version"],
                           registration.ownership(app, expected))
    if recipe != revision(candidate=info["candidate"]):
        raise ValueError("Build inputs changed")
    directory(folder)
    bundle.verify_tree(app, expected, current=True)
    target = dist / binary.name
    if target.exists() or (dist / "release-receipt.json").exists():
        raise ValueError("Preserve the existing delivery")
    binary.rename(target)
    sums = dist / "SHA256SUMS.txt"
    # Keep the original receipt independently reproducible. Never overwrite it.
    outputs = {**checked, target.name: sha(target)}
    public = dist / "download"
    public.mkdir()
    public_sums = public / sums.name
    public_sums.write_bytes("".join(f"{outputs[key]}  {key}\n" for key in (target.name, archive)).encode())
    summary = dict(build=info["build"], revision=info["revision"], installerRevision=recipe, version=host.VERSION,
                   candidate=info["candidate"], desktopReceipt=receipt, files=outputs,
                   publicSums=sha(public_sums), engine="Inno Setup 6.7.3", compilerSha256=sha(compiler()),
                   installerIndex=sha(folder / "art/files.lst"), authenticode="unsigned")
    receipt_file = dist / "release-receipt.json"
    receipt_file.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")
    print("Installer:", target, target.stat().st_size, flush=True)
    print(public_sums.read_text("ascii"), "Release receipt:", sha(receipt_file), flush=True)
    return target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path, nargs="?")
    parser.add_argument("--receipt", default="")
    args = parser.parse_args()
    dist = args.directory or Path(input("Reviewed build directory: ").strip().strip('"'))
    receipt = args.receipt or input("Desktop receipt SHA-256: ").strip()
    assemble(dist.resolve(strict=True), receipt)


if __name__ == "__main__":
    main()
