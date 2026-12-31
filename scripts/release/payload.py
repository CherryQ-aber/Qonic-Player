"""Create the sealed program tree. Build and QA tools stay outside it."""
from __future__ import annotations

from hashlib import sha256
import json
import py_compile
import shutil
import struct

from qonic_extension_api import _host as host
from qonic_player.updates.manifest import order
from qonic_player.bootstrap.visual_shader_assets import ALL_SHADERS, shader_assets_ready
from scripts.check_release_isolation import ROOT, _FORBIDDEN, runtime_sources, verify
from .windows import launcher
from .inputs import HERE, Input, inputs, sha
from .verify import safe_name


def encoded(data):
    return (json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def application_files(staging):
    staging.mkdir()
    for rel in runtime_sources():
        dest = staging / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, dest)
    verify(staging)
    if not shader_assets_ready(staging / "qml/shaders", ALL_SHADERS):
        raise ValueError("QSB package, source or shared resource mismatch")
    for rel in runtime_sources():
        source = staging / rel
        if rel.suffix == ".py":
            output = rel.with_suffix(".pyc")
            py_compile.compile(str(source), cfile=str(staging / output), dfile=rel.as_posix(),
                               doraise=True, invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH)
            yield "app/" + output.as_posix(), "Qonic", (staging / output).read_bytes()
        else:
            yield "app/" + rel.as_posix(), "QML", source.read_bytes()


def icon(file):
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtWidgets import QApplication
    from qonic_player.app.services.system_tray import create_qonic_icon

    app = QApplication.instance() or QApplication(["icon", "-platform", "offscreen"])
    image = create_qonic_icon()
    sizes = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
    index = struct.pack("<HHH", 0, 1, len(sizes))
    pixels = bytearray()
    for size in sizes:
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        if not image.pixmap(size, size).save(buf, "PNG"):
            raise ValueError("Cannot render Qonic icon")
        png = bytes(buf.data())
        index += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png),
                             6 + 16 * len(sizes) + len(pixels))
        pixels.extend(png)
    file.write_bytes(index + pixels)


def windows(directory, revision, product=host):
    directory.mkdir()
    icon(directory.parent / "Qonic.ico")
    order(product.VERSION, product.CHANNEL)
    version = product.identity(revision)
    from qonic_player.updates.trust import SOURCE
    version.update(developer=product.DEVELOPER, candidate=SOURCE is None,
                   internal_version=product.VERSION.partition("-")[0] + f".{product.BUILD_NUMBER}",
                   display_version=product.VERSION,
                   title=product.PRODUCT, build_id=version["build"])
    compiler = launcher(directory, version, source=HERE / "launcher.c")
    exe = (directory / "QonicPlayer.exe").read_bytes()
    yield "QonicPlayer.exe", "Qonic", exe
    yield "QonicRecovery.exe", "Qonic", exe
    yield "QonicUpdater.exe", "Qonic", exe
    yield "version.json", "Qonic", encoded(dict(version, revision=revision, compiler=compiler))
    for name in ("README.txt", "THIRD_PARTY_NOTICES.txt"):
        yield name, "Notices", (HERE / name).read_text("utf-8").encode("utf-8-sig")


def deploy(app, entries, records):
    for name, origin, data in entries:
        safe_name(name, _FORBIDDEN)
        dest = app / name
        if isinstance(data, Input):
            raw = data.file.read_bytes()
            digest = sha256(raw).hexdigest()
            if data.digest != digest:
                raise ValueError(f"Changed dependency: {name}")
        else:
            raw = data
            digest = sha256(raw).hexdigest()
        if name in records:
            # PySide6 wheels share a few byte-identical package initializers.
            if records[name]["sha256"] != digest:
                raise ValueError(f"Conflicting dependency: {name}")
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as f:
            f.write(raw)
        records[name] = {"bytes": len(raw), "sha256": digest, "origin": origin}


def stage(work, revision):
    app = work / host.PRODUCT
    app.mkdir()
    records = {}
    deploy(app, application_files(work / "projection"), records)
    deploy(app, windows(work / "native", revision), records)
    print("Verifying runtime pins and deploying components...", flush=True)
    deploy(app, inputs(), records)
    from .credits import codec_notices
    deploy(app, [("licenses/FFmpeg-builds.txt", "Notices", codec_notices(app))], records)
    manifest = app / "files.json"
    manifest.write_bytes(encoded({"schema": 1, "files": records}))
    return app, sha(manifest)
