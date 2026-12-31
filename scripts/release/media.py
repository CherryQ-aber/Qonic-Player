"""Build only the two external media tools in a local, disposable Windows toolchain."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile

from .fetch import ROOT, WORK, sha

PACKAGE = ROOT / "dependencies/media.json"
NAMES = ("ffmpeg.exe", "ffprobe.exe")
COMMAND = r"""prefix="$PWD/out"
export PKG_CONFIG_PATH="$(cygpath -m "$prefix")/lib/pkgconfig"
mkdir -p "$prefix/lib/pkgconfig" "$prefix/include"
make -C nvsrc PREFIX="$prefix" install
make -C zlib -j8 -f win32/Makefile.gcc libz.a
cp zlib/libz.a "$prefix/lib/"
cp zlib/zlib.h zlib/zconf.h "$prefix/include/"
cd x264src
./configure --host=x86_64-w64-mingw32 --prefix="$prefix" --enable-static --disable-cli --disable-opencl --disable-lavf --disable-ffms --disable-gpac
make -j10
make install-lib-static
pkg-config --modversion --static x264
pkg-config --modversion --static ffnvcodec
cd ..
export PKG_CONFIG_PATH="$(cygpath -m "$PWD/out")/lib/pkgconfig"
export PKG_CONFIG_LIBDIR="$PKG_CONFIG_PATH"
pkg-config --libs --cflags --static ffnvcodec x264
cd ffmpeg
./configure --prefix=/qonic --arch=x86_64 --target-os=mingw32 --disable-autodetect \
    --enable-static --disable-shared --enable-gpl --enable-version3 --enable-libx264 \
    --enable-ffnvcodec --enable-nvenc --enable-zlib --enable-w32threads --disable-pthreads \
    --disable-debug --disable-doc --disable-ffplay --extra-cflags=-I../out/include \
    --extra-ldflags=-L../out/lib --extra-ldflags=-static --extra-ldflags=-Wl,--no-insert-timestamp \
    --pkg-config-flags=--static
grep '^#define CONFIG_H264_NVENC_ENCODER 1' config_components.h
grep '^#define CONFIG_LIBX264_ENCODER 1' config_components.h
grep '^#define CONFIG_AAC_ENCODER 1' config_components.h
make -j10 ffmpeg.exe ffprobe.exe
"""


def entries():
    lock = json.loads(PACKAGE.read_bytes())
    return {item["name"]: item for item in lock["sources"] + lock["tools"]}


def member(base, name):
    parts = name.split("/")
    if any(not p or os.path.isreserved(p) or p in {".", ".."} or ":" in p or "\\" in p for p in parts):
        raise ValueError("Invalid media component path")
    path = base.joinpath(*parts)
    if path.resolve() != path or not path.is_relative_to(base):
        raise ValueError("Media input outside build root")
    return path


def unpack(base, archive, spec, folder=None):
    if (archive.stat().st_size != spec["size"] or sha(archive) != spec["sha256"]
            or archive.resolve(strict=True) != archive):
        raise ValueError(f"Media source mismatch: {archive.name}")
    # Reproduce only known tool aliases as normal files inside the scratch tree.
    aliases = []
    with tarfile.open(archive, "r|*", stream=True) as source:
        for item in source:
            if not item.isfile() and not item.islnk():
                continue
            name = item.name
            if folder is not None:
                if not item.isfile():
                    raise ValueError(f"Unexpected source alias in {archive.name}")
                name = folder + "/" + name.partition("/")[2]
            elif not name.startswith(("ucrt64/bin/", "ucrt64/include/", "ucrt64/lib/",
                                      "ucrt64/libexec/", "ucrt64/x86_64-w64-mingw32/")):
                if name != "usr/bin/make.exe":
                    continue
            target = member(base, name)
            if item.islnk():
                if not item.linkname.startswith("ucrt64/"):
                    raise ValueError("Unexpected package alias")
                aliases.append((member(base, item.linkname), target))
                continue
            target.parent.mkdir(exist_ok=True, parents=True)
            with source.extractfile(item) as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
    for src, dst in aliases:
        dst.parent.mkdir(exist_ok=True, parents=True)
        with src.open("rb") as a, dst.open("xb") as b:
            shutil.copyfileobj(a, b)


def build(cache):
    work = Path(os.environ.get("QONIC_MEDIA_WORK", ROOT / "build/media-src"))
    target = WORK / "media"
    if (not work.is_absolute() or work.resolve() != work or work.anchor.startswith("\\\\")
            or not str(work).isascii() or any(c.isspace() for c in str(work)) or len(str(work)) > 100):
        raise ValueError("Set QONIC_MEDIA_WORK to a new short ASCII path without spaces")
    if target.exists():
        list(binaries())
        return
    git = Path(os.environ.get("QONIC_GIT_USR_BIN", Path(os.environ["ProgramFiles"]) / "Git/usr/bin"))
    if not git.is_absolute() or not (git / "bash.exe").is_file():
        raise FileNotFoundError("Install Git for Windows or set QONIC_GIT_USR_BIN")
    work.mkdir(exist_ok=False, parents=True)
    spec = json.loads(PACKAGE.read_bytes())
    for tool in spec["tools"]:
        unpack(work, cache / tool["name"], tool)
    for source, name in zip(spec["sources"], ("x264src", "nvsrc", "ffmpeg", "zlib"), strict=True):
        unpack(work, cache / source["name"], source, name)
    for sub in ("out", "profile", "tmp"):
        (work / sub).mkdir()
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "PROGRAMFILES",
                                     "PUBLIC", "OS", "PROCESSOR_ARCHITECTURE", "PATHEXT") if k in os.environ}
    env.update(PATH=os.pathsep.join(map(str, (work / "ucrt64/bin", work / "usr/bin", git,
                                             Path(env["SYSTEMROOT"]) / "System32", env["SYSTEMROOT"]))),
               HOME=str(work / "profile"), USERPROFILE=str(work / "profile"), GIT_CONFIG_NOSYSTEM="1",
               GIT_CEILING_DIRECTORIES=str(work), TEMP=str(work / "tmp"), TMP=str(work / "tmp"),
               LANG="C", LC_ALL="C", MSYSTEM="UCRT64", TZ="UTC", SOURCE_DATE_EPOCH="1777852800",
               NUMBER_OF_PROCESSORS="10")
    print("Building FFmpeg and FFprobe, see", work / "build.log", flush=True)
    with (work / "build.log").open("xb") as log:
        subprocess.run([git / "bash.exe", "--noprofile", "--norc", "-e", "-u", "-o", "pipefail",
                        "-c", COMMAND], cwd=work, env=env, stdout=log, stderr=subprocess.STDOUT,
                       check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    target.mkdir()
    checks = {"recipe": sha(PACKAGE), "script": sha(Path(__file__))}
    for name in NAMES:
        src = work / "ffmpeg" / name
        checks[name] = sha(src)
        shutil.copyfile(src, target / name)
    (target / "inputs.json").write_text(json.dumps(checks, indent=2), encoding="ascii")


def binaries():
    folder = WORK / "media"
    record = json.loads((folder / "inputs.json").read_bytes())
    if record["recipe"] != sha(PACKAGE) or record["script"] != sha(Path(__file__)):
        raise ValueError("Media recipe changed. Use new build outputs.")
    for name in NAMES:
        p = member(folder, name)
        if sha(p) != record[name]:
            raise ValueError(f"Media output mismatch: {name}")
        yield p, record[name]
