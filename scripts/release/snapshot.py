"""Compute a source identity without requiring a Git checkout or signing credentials."""
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import struct
import sys

from scripts.check_release_isolation import ROOT, runtime_sources
from .inputs import sha


def build_root():
    """Optionally use an existing dedicated scratch folder on a larger disk."""
    raw = os.environ.get("QONIC_BUILD_OUTPUT")
    if not raw:
        return ROOT
    path = Path(raw)
    if (not path.is_absolute() or path.anchor.startswith("\\\\") or path.resolve(strict=True) != path
            or not path.is_dir() or path == path.parent or ROOT.is_relative_to(path)):
        raise ValueError("Choose an ordinary, dedicated local output folder")
    return path


def revision(*, candidate=False):
    from .publish import check_config
    if (sys.platform != "win32" or platform.python_version() != "3.14.5" or struct.calcsize("P") != 8
            or Path(sys.prefix).resolve() != ROOT / ".venv"):
        raise ValueError("Use CPython 3.14.5 Windows x64 in .venv")
    check_config(candidate=candidate)
    if not candidate:
        raise ValueError("This snapshot only produces offline developer builds. Use --candidate.")
    data = sha256()
    inputs = set(runtime_sources())
    for folder in ("scripts", "dependencies", "LICENSES"):
        for source in (ROOT / folder).rglob("*"):
            if source.is_file() and not any(p == "__pycache__" for p in source.parts):
                inputs.add(source.relative_to(ROOT))
    inputs.update(Path(n) for n in ("Build_Qonic_Release.bat", "Build_Qonic_Installer.bat",
                                   "LICENSE", "docs/osu/LICENCE", "docs/osu/framework-LICENCE"))
    for rel in sorted(inputs, key=Path.as_posix):
        source = ROOT / rel
        if source.resolve(strict=True) != source or not source.is_file():
            raise ValueError(f"Unapproved build file: {rel}")
        data.update(rel.as_posix().encode("utf8") + b"\0" + bytes.fromhex(sha(source)))
    # The desktop identity schema uses a 40-character source identifier.
    return data.hexdigest()[:40]


def artwork_status():
    """Keep the source layout intact. No placeholder images or automatic downloads."""
    assets = json.loads((ROOT / "dependencies/artwork.json").read_bytes())
    missing = [name for name in assets if not (ROOT / name).is_file()]
    changed = [name for name in assets if name not in missing and sha(ROOT / name) != assets[name]["sha256"]]
    if missing:
        print(f"Artwork not installed: {len(missing)}. Some record and stage textures are unavailable.")
    if changed:
        print(f"Locally modified artwork: {len(changed)}. Review rights before distributing.")
    return {"unavailable": missing, "modified": changed}
