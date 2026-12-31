"""Prepare an empty build venv from public, content-addressed Windows inputs."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
import json
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / "build" / "release-inputs"
HOSTS = {"www.python.org", "files.pythonhosted.org", "download-r2.pytorch.org", "github.com",
         "codeload.github.com", "raw.githubusercontent.com", "cloud.cp.jku.at"}
REDIRECTS = HOSTS | {"release-assets.githubusercontent.com", "download.pytorch.org"}


def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def acquire(cache, offline, item):
    name, spec = item
    link = urlsplit(spec["url"])
    if (link.scheme != "https" or link.netloc not in HOSTS or Path(name).name != name
            or ":" in name or name in ("", ".", "..")):
        raise ValueError("Invalid dependency record")
    target = cache / name
    if not target.exists():
        if offline:
            raise FileNotFoundError(f"Not in the verified cache: {name}")
        print("Fetching", name, flush=True)
        with TemporaryDirectory(dir=cache) as work:
            file = Path(work) / name
            with urlopen(spec["url"], timeout=120) as src, file.open("xb") as tmp:
                endpoint = urlsplit(src.url)
                if endpoint.scheme != "https" or endpoint.netloc not in REDIRECTS:
                    raise ValueError("Unexpected artifact server")
                while block := src.read(1024 * 512):
                    tmp.write(block)
                    if tmp.tell() > 512 * 1024**2:
                        raise ValueError(f"Oversized dependency: {name}")
            if sha(file) != spec["sha256"]:
                raise ValueError(f"Download mismatch: {name}")
            file.rename(target)
    if target.resolve(strict=True) != target or sha(target) != spec["sha256"]:
        raise ValueError(f"Input mismatch: {name}. Check the origin before retrying.")
    return target


def pip(*args):
    subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", "-m", "pip", "--isolated",
                    "--disable-pip-version-check", "--no-cache-dir", *args],
                   check=True, cwd=ROOT)


def build_dbn(cache):
    """Compile the BSD implementation. Never fetch the separate madmom model files."""
    folder = ROOT / "build"
    with TemporaryDirectory(dir=folder, prefix="dbn-") as job:
        source = Path(job)
        with ZipFile(cache / "madmom.zip") as archive:
            for item in archive.infolist():
                rel = item.filename.partition("/")[2]
                if item.is_dir() or not (rel in {"setup.py", "pyproject.toml", "README.rst",
                                                  "CHANGES.rst", "LICENSE", "MANIFEST.in"}
                                         or rel.startswith(("madmom/", "bin/"))):
                    continue
                target = (source / rel).resolve()
                if not target.is_relative_to(source) or ":" in rel or "\\" in rel:
                    raise ValueError("Unexpected DBN source layout")
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as out:
                    out.write(archive.read(item))
        module = source / "madmom/models"
        module.mkdir(exist_ok=True)
        for name in ("LICENSE", "__init__.py"):
            shutil.copyfile(cache / ("models-" + name), module / name)
        pip("install", "--no-index", "--no-deps", "--no-compile", "--no-build-isolation",
            "--force-reinstall", str(source))

    # Compiled modules have compiler- and build-specific hashes. Record only the
    # local output of this pinned source build, never relax other wheel checks.
    from importlib import metadata
    from .inputs import files, fingerprint, site
    compiled = metadata.distribution("madmom")
    if compiled.version != "0.17.dev0":
        raise ValueError("Unexpected DBN version")
    digest = fingerprint(files(site("engine"), compiled))
    (WORK / "dbn.sha256").write_text(digest + "\n", encoding="ascii")


def unpack(cache):
    from .inputs import MEDIA
    for name in ("python.zip", "final0.ckpt"):
        dest = WORK / name
        src = cache / name
        if not dest.exists():
            shutil.copyfile(src, dest)
        if sha(dest) != sha(src):
            raise ValueError(f"Check cached file {name}")
    with ZipFile(cache / "ffmpeg.zip") as archive:
        for name, digest in MEDIA.items():
            item, = [n for n in archive.namelist() if n.endswith("/bin/" + name)]
            target = WORK / name
            if not target.exists():
                with archive.open(item) as src, target.open("xb") as out:
                    shutil.copyfileobj(src, out)
            if sha(target) != digest:
                raise ValueError(f"Media build mismatch: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / "build/downloads")
    parser.add_argument("--offline", action="store_true", help="Require the complete verified cache")
    parser.add_argument("--download-only", action="store_true", help="Do not install or compile")
    args = parser.parse_args()
    if (sys.platform != "win32" or platform.python_version() != "3.14.5"
            or struct.calcsize("P") != 8 or Path(sys.prefix).resolve() != ROOT / ".venv"):
        raise SystemExit("Use the local .venv with CPython 3.14.5 x64 on Windows")
    cache = args.cache.absolute()
    for path in (WORK, cache):
        if path.resolve() != path:
            raise ValueError("Choose an ordinary local directory")
        path.mkdir(parents=True, exist_ok=True)
    lock = json.loads((ROOT / "dependencies/windows.json").read_bytes())
    with ThreadPoolExecutor(max_workers=4) as pool:
        paths = list(pool.map(lambda pair: acquire(cache, args.offline, pair), lock.items()))
    print("Verified", len(paths), "inputs", flush=True)
    if args.download_only:
        return
    pip("install", "--no-deps", "--no-index", "--no-compile", "--only-binary", ":all:",
        *(str(p) for p in paths if p.suffix == ".whl"))
    unpack(cache)
    build_dbn(cache)
    print("Windows inputs ready. Run Build_Qonic_Release.bat --candidate")


if __name__ == "__main__":
    main()
