"""Offline developer build; never compile shaders during player startup."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from qonic_player.bootstrap.visual_shader_assets import (
    ALL_SHADERS, AETHER_SHADERS, ECHO_SHADERS, LIBRARY_SHADERS, NEXUS_SHADERS, NEXUS_TABLE,
    RAVE_SHADERS, STARTUP_SHADERS,
    digest, source_digest,
)

DIRECTORY = ROOT / "qml" / "shaders"


def find_qsb(explicit: str | None) -> str:
    if explicit:
        return explicit
    spec = importlib.util.find_spec("PySide6")
    if spec and spec.origin:
        package = Path(spec.origin).parent
        for folder in (package, package / "Qt" / "libexec", package / "Qt" / "bin"):
            for name in ("qsb.exe", "qsb"):
                candidate = folder / name
                if candidate.is_file():
                    return str(candidate)
    for name in ("pyside6-qsb", "qsb", "qsb-qt6"):
        executable = shutil.which(name)
        if executable:
            return executable
    raise SystemExit("Qt Shader Tools qsb not found; use --qsb <matching Qt qsb executable>.")


def find_fxc() -> Path | None:
    """Optional, build-time only. Use the Developer Prompt or a Windows SDK."""
    if sys.platform != "win32":
        return None
    compiler = shutil.which("fxc.exe")
    if compiler:
        return Path(compiler)
    kits = Path(os.environ.get("ProgramFiles(x86)", os.environ["ProgramFiles"])) / "Windows Kits/10/bin"
    return max(kits.glob("10.*/x64/fxc.exe"), default=None)


def add_dxbc(compiler: Path, output: Path) -> None:
    """Compile qsb's exact HLSL once, keeping it and every other backend as fallbacks."""
    from PySide6.QtGui import QShader, QShaderCode, QShaderKey

    program = QShader.fromSerialized(output.read_bytes())
    hlsl = QShaderKey(QShader.Source.HlslShader, 50)
    dxbc = QShaderKey(QShader.Source.DxbcShader, 50)
    source = output.with_suffix(".hlsl")
    target = output.with_suffix(".dxbc")
    code = program.shader(hlsl)
    if not code.shader():
        raise RuntimeError(f"Missing HLSL 5.0: {output.name}")
    source.write_bytes(bytes(code.shader()))
    profile = "vs_5_0" if output.stem.endswith(".vert") else "ps_5_0"
    subprocess.run([compiler, "/nologo", "/E", bytes(code.entryPoint()).decode("ascii"),
                    "/T", profile, "/Fo", target, source], check=True, timeout=30,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    blob = target.read_bytes()
    if not blob.startswith(b"DXBC"):
        raise RuntimeError(f"Invalid D3D bytecode: {output.name}")
    program.setShader(dxbc, QShaderCode(blob, code.entryPoint()))
    program.setResourceBindingMap(dxbc, program.nativeResourceBindingMap(hlsl))
    output.write_bytes(bytes(program.serialized()))


def bake_lanes(path):
    """Nexus 05's nine per-lane random values. Store adjacent high/low RGB rows, no alpha."""
    from PySide6.QtGui import QImage, qRgb

    table = QImage(260, 6, QImage.Format.Format_RGB32)
    seed = 505
    for x in range(table.width()):
        for row in range(0, 6, 2):
            rgb = []
            for _ in range(3):
                seed = (1664525 * seed + 1013904223) & 0xffffffff
                rgb.append(seed >> 16)
            table.setPixel(x, row, qRgb(*(v >> 8 for v in rgb)))
            table.setPixel(x, row + 1, qRgb(*(v & 255 for v in rgb)))
    if not table.save(str(path), "PNG"):
        raise RuntimeError("Could not save the Nexus parameter table")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qsb")
    parser.add_argument("--fxc", type=Path, help="Windows SDK fxc.exe for offline D3D11 compilation")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--nexus-only", action="store_true")
    group.add_argument("--aether-only", action="store_true")
    group.add_argument("--echo-only", action="store_true")
    group.add_argument("--rave-only", action="store_true")
    group.add_argument("--startup-only", action="store_true")
    group.add_argument("--library-only", action="store_true")
    args = parser.parse_args()
    qsb = find_qsb(args.qsb)
    fxc = args.fxc or find_fxc()
    if not fxc:
        print("No Windows SDK fxc found. HLSL fallback only. Rebuild with fxc before committing.")
    # Some Windows GUI builds open a modal dialog for --version. Bake instead.
    print(f"Baking with {qsb}", flush=True)
    if args.nexus_only:
        shaders = NEXUS_SHADERS
    elif args.aether_only:
        shaders = AETHER_SHADERS
    elif args.echo_only:
        shaders = ECHO_SHADERS
    elif args.rave_only:
        shaders = RAVE_SHADERS
    elif args.startup_only:
        shaders = STARTUP_SHADERS
    elif args.library_only:
        shaders = LIBRARY_SHADERS
    else:
        shaders = ALL_SHADERS
    with tempfile.TemporaryDirectory(dir=DIRECTORY) as tmp:
        stage = Path(tmp)
        manifest = {"schema": 1, "files": {}}
        if shaders != ALL_SHADERS:
            manifest = json.loads((DIRECTORY / "manifest.json").read_text(encoding="utf-8"))
        table = stage / NEXUS_TABLE
        if "nexus.vert" in shaders:
            bake_lanes(table)
        for name in shaders:
            source = DIRECTORY / name
            source_hash = source_digest(source, table=table)
            output = stage / (name + ".qsb")
            subprocess.run([qsb, "--glsl", "100 es,120,150", "--hlsl", "50",
                            "--msl", "12", "-o", str(output), str(source)], check=True, timeout=30,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if not output.is_file() or output.stat().st_size == 0:
                raise RuntimeError(f"Missing shader output: {name}")
            if fxc:
                add_dxbc(fxc, output)
            if source_digest(source, table=table) != source_hash:
                raise RuntimeError(f"Source changed during compilation: {name}")
            manifest["files"][name] = {"source": source_hash, "package": digest(output)}
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        for name in shaders:
            os.replace(stage / (name + ".qsb"), DIRECTORY / (name + ".qsb"))
        if table.is_file():
            os.replace(table, DIRECTORY / NEXUS_TABLE)
        os.replace(stage / "manifest.json", DIRECTORY / "manifest.json")
    print("Shader packages built. Restart player to activate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
