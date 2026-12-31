"""Read-only dependency selection. Pin filenames and content, not a copy of an environment."""
from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
from zipfile import ZipFile

from .selection import LICENSES, MODEL, ROOT, include, sha

HERE = Path(__file__).resolve().parent
CACHE = ROOT / "build/release-inputs"
PYTHON = "3.14.5"
EMBED = "ba6bd811c4eedb19195cf275770ef127e893d63701e24152606e2cb76f6d876a"
MEDIA = {
    "ffmpeg.exe": "09948d4cdd0650da6ff5a87577469f2a218dc2615ae379f8f734d24c49de0f73",
    "ffprobe.exe": "a6618e99bb58869ded3c6f37b53aa1a8d701c3591dbb7b5b317d47369c112be2",
}
CRT = "14.52.37025"
SITES = ("player", "engine")
INFERENCE = {
    "__init__.py", "inference.py", "preprocessing.py", "utils.py",
    "model/__init__.py", "model/beat_tracker.py", "model/postprocessor.py", "model/roformer.py",
}


def selected(path):
    if not include(path):
        return False
    rel = path.as_posix()
    if path.parts[0] == "beat_this":
        return "/".join(path.parts[1:]) in INFERENCE
    if path.parts[0] == "PySide6":
        # Unused modules with licensing terms distinct from the LGPL Qt runtime.
        if "Timeline" in path.parts or path.name.startswith(("Qt6QuickTimeline", "Qt6NetworkAuth")):
            return False
        # These optional plug-ins require libraries outside this runtime.
        if set(path.parts) & {"DesignSupport", "StateMachine", "vectorimageformats"}:
            return False
        return ("designer" not in path.parts and path.suffix not in (".qmltypes", ".metainfo")
                and path.name not in ("QtTest.pyd", "Qt6Test.dll")
                and not path.name.startswith(("Qt6WebEngineQuick", "Qt6QmlDesignSupport")))
    if ".dist-info" in path.parts[0] or any(x in path.name.lower() for x in ("license", "copying", "notice")):
        return True
    if rel.startswith("numba/np/ufunc/tbbpool."):  # No TBB. Keep OpenMP and workqueue.
        return False
    if rel.startswith(("torch/utils/benchmark/", "torch/_vendor/quack/bench/", "torch/utils/model_dump/",
                       "torchgen/packaged/", "sklearn/svm/src/", "numba/cuda/")):
        return False
    if rel in {"networkx/generators/atlas.dat.gz", "sympy/testing/runtests_pytest.py",
               "torch/_dynamo/testing.py", "torch/onnx/testing.py"}:
        return False
    return path.suffix.lower() in {
        ".py", ".pyi", ".pyd", ".dll", ".json", ".pem", ".msgpack", ".cfg", ".txt", ".npz",
        ".js", ".css", ".html", ".yaml", ".xsl", ".lark",
    }


def site(channel):
    return (ROOT / ".venv/Lib/site-packages").resolve(strict=True)


@dataclass(frozen=True)
class Input:
    file: Path
    digest: str


def files(folder, distribution):
    result = {}
    for item in distribution.files or ():
        rel = Path(item)
        if not selected(rel):
            continue
        if rel in result or not item.hash or item.hash.mode != "sha256":
            raise ValueError(f"Invalid RECORD entry: {rel}")
        src = (folder / rel).resolve(strict=True)
        if not src.is_relative_to(folder):
            raise ValueError(f"Outside site-packages: {rel}")
        digest = base64.urlsafe_b64decode(item.hash.value + "=").hex()
        if len(digest) != 64 or src.stat().st_size != item.size:
            raise ValueError(f"Invalid RECORD: {rel}")
        result[rel] = Input(src, digest)
    if not result:
        raise ValueError(f"Empty distribution: {distribution.name}")
    return result


def fingerprint(items):
    digest = hashlib.sha256()
    for path, item in sorted(items.items(), key=lambda pair: pair[0].as_posix()):
        digest.update(path.as_posix().encode("utf-8") + b"\0" + bytes.fromhex(item.digest))
    return digest.hexdigest()


def crt_files():
    base = Path(os.environ["ProgramFiles"]) / "Microsoft Visual Studio"
    default = next(base.glob(f"*/Community/VC/Redist/MSVC/{CRT}/x64/Microsoft.VC145.CRT"), None)
    folder = Path(os.environ.get("QONIC_BUILD_CRT", default or ""))
    if not folder.is_absolute() or not folder.is_dir():
        raise FileNotFoundError(f"Set QONIC_BUILD_CRT to the x64 VC145 {CRT} directory")
    return {Path(p.name): Input(p, sha(p)) for p in folder.glob("*.dll")}


def libraries(channel, lock):
    folder = site(channel)
    installed = {d.name.lower(): d for d in metadata.distributions(path=[str(folder)])}
    for key, digest in lock[channel].items():
        name, version = key.split("==")
        dist = installed.get(name.lower())
        if not dist or dist.version != version:
            raise ValueError(f"Missing pinned {channel} input: {key}")
        items = files(folder, dist)
        if name == "madmom":
            digest = (CACHE / "dbn.sha256").read_text("ascii").strip()
        if fingerprint(items) != digest:
            raise ValueError(f"Changed {channel} distribution or file selection: {key}")
        yield dist, items


def license_id(dist):
    specific = {
        "jinja2": "BSD-3-Clause",
        "torchaudio": "BSD-2-Clause",
        "madmom": "BSD-2-Clause (code only, no model files)",
        "scipy": "BSD-3-Clause + bundled dependencies (see LICENSE)",
        "soundfile": "BSD-3-Clause + libsndfile LGPL-2.1+",
    }
    value = specific.get(dist.name.lower()) or dist.metadata.get("License-Expression") or dist.metadata["License"]
    if not value or len(value) > 300:
        raise ValueError(f"Review license: {dist.name}")
    return value


def inputs():
    from .credits import notices, notice
    for name, path, digest in notices():
        yield f"licenses/{name}", "Notices", Input(path, digest)
    data = json.loads((HERE / "pins.json").read_text("utf-8"))
    crt = crt_files()
    if fingerprint(crt) != data["crt"]:
        raise ValueError("Changed VC145 redistributables")
    py = CACHE / "python.zip"
    if sha(py) != EMBED:
        raise ValueError("Changed embedded Python")
    model = CACHE / "final0.ckpt"
    media = CACHE
    yield "engine/final0.ckpt", "Final0", Input(model, MODEL)
    for name, digest in MEDIA.items():
        yield f"media/{name}", "Gyan FFmpeg 8.1.1", Input(media / name, digest)
    for name, digest in LICENSES.items():
        yield f"licenses/{name}", "SPDX", Input(notice(name), digest)
    for channel in SITES:
        with ZipFile(py) as source:
            for name in source.namelist():
                if Path(name) in crt or name in ("python314._pth", "python.cat", "pythonw.exe", "_remote_debugging.pyd"):
                    continue
                yield f"{channel}/{name}", f"CPython {PYTHON}", source.read(name)
        search = "python314.zip\n.\npackages\n" + ("../app\n" if channel == "player" else "")
        yield f"{channel}/python314._pth", "Import paths", search.encode()
        for name, item in crt.items():
            yield f"{channel}/{name}", f"VC145 {CRT}", item
        records = ["Distribution\tLicense\tSource\tNotice paths"]
        for dist, selected_files in libraries(channel, data):
            name = dist.name
            source = {
                "madmom": "https://github.com/CPJKU/madmom/tree/27f032e8947204902c675e5e341a3faf5dc86dae",
                "torch": "https://download.pytorch.org/whl/cpu/torch/",
                "torchaudio": "https://download.pytorch.org/whl/cpu/torchaudio/",
            }.get(name.lower(), f"https://pypi.org/project/{name}/{dist.version}/")
            notices = [rel.as_posix() for rel in selected_files if any(
                t in rel.name.lower() for t in ("license", "copying", "copyright", "notice"))]
            if not notices:
                raise ValueError(f"Check copyright files for {name}")
            records.append(f"{name}=={dist.version}\t{license_id(dist)}\t{source}\t{', '.join(sorted(notices))}")
            for rel, item in selected_files.items():
                yield f"{channel}/packages/{rel.as_posix()}", f"{name}=={dist.version}", item
        yield f"licenses/{channel}.tsv", "Notices", ("\n".join(records) + "\n").encode("utf-8-sig")
