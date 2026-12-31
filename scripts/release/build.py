"""Build an immutable Windows x64 directory and its transfer ZIP."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
from tempfile import mkdtemp
from zipfile import ZIP_DEFLATED, ZipFile

from qonic_extension_api import _host as host
from qonic_player.updates.bundle import identity, inventory
from qonic_player.updates.helper import RUNTIME
from .snapshot import revision, artwork_status, build_root

from .inputs import sha
from .offline import preflight
from .payload import encoded, stage
from .publish import check_config, draft
from .verify import verify_desktop

def category(name):
    if name == "QonicUpdater.exe" or name.startswith("app/qonic_player/updates/") or name in {
        "app/qml/components/SoftwareUpdate.qml", "app/qonic_player/app/viewmodels/updates.pyc",
    }:
        return "updater"
    qt = "player/packages/PySide6/"
    if name.startswith(qt):
        rel = name[len(qt):].lower()
        if "webengine" in rel or rel.startswith("resources/"):
            return "webengine"
        if rel.startswith(("avcodec-", "avformat-", "avutil-", "swscale-", "swresample-")):
            return "qt_ffmpeg"
        return "qt"
    for prefix, label in (
        ("engine/final0.ckpt", "final0"), ("engine/", "engine"), ("media/", "media"),
        ("player/packages/shiboken6/", "qt"), ("player/packages/", "player_packages"),
        ("player/", "player_runtime"), ("app/qml/", "qml"), ("app/", "core_sdk"),
        ("QonicPlayer.exe", "launcher"), ("QonicRecovery.exe", "recovery"),
    ):
        if name.startswith(prefix):
            return label
    return "notices_and_inventory"


def transfer(app, archive, manifest):
    """Seal the program only, then independently read and hash every archive member."""
    files = json.loads((app / "files.json").read_bytes())["files"]
    files["files.json"] = {"bytes": (app / "files.json").stat().st_size, "sha256": manifest, "origin": "Qonic"}
    groups, packed, deps = Counter(), Counter(), Counter()
    with ZipFile(archive, "x", compression=ZIP_DEFLATED, compresslevel=5) as z:
        for name in sorted(files):
            z.write(app / name, f"{app.name}/{name}")
    with ZipFile(archive) as z:
        if z.namelist() != [f"{app.name}/{name}" for name in sorted(files)]:
            raise ValueError("Unexpected ZIP inventory")
        for name, entry in files.items():
            info = z.getinfo(f"{app.name}/{name}")
            with z.open(info) as stream:
                if info.file_size != entry["bytes"] or hashlib.file_digest(stream, "sha256").hexdigest() != entry["sha256"]:
                    raise ValueError(f"ZIP verification failed for {name}")
            groups[category(name)] += info.file_size
            packed[category(name)] += info.compress_size
            deps[name.split("/")[0] + "/" + entry["origin"]] += info.file_size
    return dict(files=len(files), bytes=groups.total(), zip_bytes=archive.stat().st_size,
                groups=groups, compressed_members=packed, by_origin=deps)


def move_output(source, directory, name):
    src, dest = source.resolve(strict=True), (directory / name).resolve()
    if (not src.is_relative_to(build_root() / "build") or dest.parent != directory
            or not dest.is_relative_to(build_root()) or dest.exists()):
        raise ValueError("Unsafe or occupied output")
    src.rename(dest)
    return dest


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", action="store_true",
                        help="Unsigned developer build without an update publisher")
    args = parser.parse_args()
    rev = revision(candidate=args.candidate)
    product = host.identity(rev)
    stem = f"{host.VERSION}-{product['build']}"
    label = f"Qonic-{stem}"
    dist = build_root() / "dist"
    builds = build_root() / "build"
    for path in (dist, builds):
        if path.resolve() != path:
            raise ValueError("Linked build or distribution directory")
        path.mkdir(parents=True, exist_ok=True)
    work = Path(mkdtemp(prefix="p-", dir=builds))
    print("Input revision:", rev, "\nBuild:", work, flush=True)
    report = artwork_status()
    app, manifest = stage(work, rev)
    print("Checking embedded Python and Qt...", flush=True)
    preflight(app, work / "preflight")
    count = verify_desktop(app, manifest)
    identity(app, current=True)
    files, _, _ = inventory((app / "files.json").read_bytes(), manifest)
    if not RUNTIME <= files.keys():
        raise ValueError("Detached updater component missing")
    print(f"Verified {count} files. Writing and verifying ZIP...", flush=True)
    ready = work / "ready"
    ready.mkdir()
    archive = ready / f"QonicPlayer-{host.VERSION}-win-{host.ARCHITECTURE}.zip"
    sizes = transfer(app, archive, manifest)
    outputs = {}
    summary = ready / "inventory.json"
    archive_hash = sha(archive)
    statement = draft(rev, sizes["zip_bytes"], archive_hash, manifest, sizes["bytes"])
    for name, value in (("update.unsigned.json", statement), ("release-notes.json", statement["releaseNotes"])):
        path = ready / name
        path.write_bytes(encoded(value))
        outputs[path] = sha(path)
    summary.write_bytes(encoded(dict(revision=rev, **product, candidate=args.candidate, manifest_sha256=manifest,
                                     helper_bytes=sum(files[name]["bytes"] for name in RUNTIME),
                                     artwork=report, preflight="passed", **sizes)))
    if rev != revision(candidate=args.candidate):
        raise ValueError("Release inputs changed during build")
    move_output(app, ready, app.name)
    outputs.update({archive: archive_hash, summary: sha(summary), ready / app.name / "files.json": manifest})
    (ready / "SHA256SUMS.txt").write_text(
        "".join(f"{value}  {path.relative_to(ready).as_posix()}\n" for path, value in outputs.items()), "utf-8")
    name = label if not (dist / label).exists() else work.name
    dest = move_output(ready, dist, name)
    print("Receipt:", sha(dest / "SHA256SUMS.txt"))
    print("Verified directory:", dest / app.name, "\nZIP:", dest / archive.name, "\nManifest:", manifest)


if __name__ == "__main__":
    main()
