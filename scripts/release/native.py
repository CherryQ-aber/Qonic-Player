"""Select unmodified native redistributables without changing the build environment."""
from __future__ import annotations

import json
from pathlib import Path
from zipfile import ZipFile

from .fetch import ROOT, WORK, sha

LOCK = json.loads((ROOT / "dependencies/runtime.json").read_bytes())
NUGET = "intelopenmp.redist.win.2026.2.0.864.nupkg"


def prepare_openmp(cache):
    package = cache / NUGET
    digest = json.loads((ROOT / "dependencies/windows.json").read_bytes())[NUGET]["sha256"]
    if sha(package) != digest:
        raise ValueError("Unverified Intel distribution")
    target = WORK / "intel"
    target.mkdir(exist_ok=True)
    if target.resolve() != target:
        raise ValueError("Invalid runtime input directory")
    with ZipFile(package) as archive:
        for name, expected in LOCK["intel"].items():
            path = target / name
            if name not in ("libiomp5md.dll", "libiompstubs5md.dll"):
                raise ValueError("Unexpected Intel library")
            if not path.exists():
                with path.open("xb") as out:
                    out.write(archive.read("runtimes/win-x64/native/" + name))
            if path.resolve() != path or sha(path) != expected:
                raise ValueError(f"Unexpected Intel runtime: {name}")
        for src, notice in [("license.txt", "Intel-OpenMP.txt"),
                            ("share/doc/compiler/licensing/openmp/third-party-programs.txt",
                             "Intel-third-party-programs.txt")]:
            if archive.read(src) != (ROOT / "LICENSES" / notice).read_bytes():
                raise ValueError("Intel notices have changed")


def select(channel, rel, current, crt):
    """Called only after checking the original distribution fingerprint."""
    name = rel.name.lower()
    if name in LOCK["intel"]:
        if (channel != "engine" or rel.as_posix() != "torch/lib/" + name
                or current.digest != LOCK["intel"][name]):
            raise ValueError("Unreviewed Intel library")
        return WORK / "intel" / name, current.digest
    name = LOCK["aliases"].get(name, name)
    if name not in LOCK["microsoft"]:
        return current.file, current.digest
    # Some wheels use an import alias. Preserve that name and the vendor's original PE bytes.
    home = crt[Path("msvcp140.dll")].file.parent
    subdir = {"vcomp140.dll": "OpenMP", "vcamp140.dll": "CXXAMP"}.get(name, "CRT")
    path = home / name if subdir == "CRT" else home.parent / ("Microsoft.VC145." + subdir) / name
    expected = LOCK["microsoft"][name]
    if sha(path) != expected:
        raise ValueError(f"Use the pinned MSVC x64 {subdir} files for {name}")
    return path, expected
