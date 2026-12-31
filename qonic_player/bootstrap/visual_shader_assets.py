"""Gate project-owned offline-baked shader assets."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

SHADERS = ("core_material.frag", "orbit_field.frag", "osu_orbit.frag")


ENVIRONMENT_SHADERS = ("environment.frag", "travel.vert", "travel.frag")
RECORD_OPENING_SHADERS = ("awakening_record.frag",)
STARTUP_SHADERS = RECORD_OPENING_SHADERS
NEXUS_SHADERS = ("nexus.vert", "nexus.frag", "nexus_glow.frag")
AETHER_SHADERS = ("aether.vert", "aether.frag", "nexus_glow.frag")
ECHO_CORE_SHADERS = ("echo_disc.frag", "echo_spectrum.frag", "echo_ripples.frag", "echo_environment.frag")
ECHO_BEACH_SHADERS = ("echo_beach.frag", "echo_crab.frag")
ECHO_WORLD_SHADERS = ("echo_world.frag", "echo_life.frag", "echo_print.frag")
ECHO_DEEP_SHADERS = ("echo_deep.frag", "echo_whale.vert", "echo_whale.frag", "echo_jelly.vert", "echo_jelly.frag",
                     "echo_school.vert", "echo_school.frag")
ECHO_LIGHT_SHADERS = ("echo_disc.frag", "echo_deep.frag", "echo_whale.frag", "echo_jelly.vert", "echo_school.vert")
ECHO_STUDY_SHADERS = ("echo_study.frag", "echo_page.vert", "echo_page.frag", "echo_butterfly.vert",
                      "echo_butterfly.frag")
ECHO_SHADERS = ECHO_CORE_SHADERS + ECHO_BEACH_SHADERS + ECHO_WORLD_SHADERS + ECHO_DEEP_SHADERS + ECHO_STUDY_SHADERS
RAVE_SHADERS = ("rave_mirror.frag", "rave_floor.frag")
LIBRARY_SHADERS = ("library_ambient.frag", "library_surface.frag")
ALL_SHADERS = tuple(dict.fromkeys(
    SHADERS + ENVIRONMENT_SHADERS + STARTUP_SHADERS + NEXUS_SHADERS + AETHER_SHADERS
    + ECHO_SHADERS + RAVE_SHADERS + LIBRARY_SHADERS
))
NEXUS_TABLE = "nexus_lanes.png"
FILAMENT_PASSES = ("nexus.vert", "nexus.frag", "aether.vert", "aether.frag")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_digest(path: Path, *, table: Path | None = None) -> str:
    """Include each pass's static data dependencies in the same readiness gate."""
    if path.name in FILAMENT_PASSES:
        shared = path.with_name("filament.glsl").read_bytes()
        if path.name == "nexus.vert":
            shared += b"\0" + (table or path.with_name(NEXUS_TABLE)).read_bytes()
        return hashlib.sha256(path.read_bytes() + b"\0" + shared).hexdigest()
    elif path.name in ("echo_study.frag", "echo_page.frag", "echo_butterfly.frag"):
        extra = path.with_name("echo_study.glsl")
    elif path.name in (*ECHO_LIGHT_SHADERS, "echo_environment.frag", "echo_world.frag", "echo_life.frag"):
        extra = path.with_name("echo_grain.glsl")
    elif path.name in (*ECHO_BEACH_SHADERS, "echo_ripples.frag"):
        extra = path.with_name("echo_shore.glsl")
    else:
        return digest(path)
    shared = extra.read_bytes()
    if path.name in ECHO_LIGHT_SHADERS:
        shared += b"\0" + path.with_name("echo_caustic.glsl").read_bytes()
    if path.name in ("echo_world.frag", "echo_life.frag"):
        shared += b"\0" + path.with_name("echo_pond.glsl").read_bytes()
    return hashlib.sha256(path.read_bytes() + b"\0" + shared).hexdigest()


def shader_assets_ready(directory: Path, shaders: tuple[str, ...] = SHADERS) -> bool:
    if os.environ.get("QONIC_DISABLE_VISUAL_SHADERS") == "1":
        return False
    try:
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        if manifest["schema"] != 1:
            return False
        for name in shaders:
            if manifest["files"][name] != {
                "source": source_digest(directory / name),
                "package": digest(directory / (name + ".qsb")),
            } or not (directory / (name + ".qsb")).stat().st_size:
                return False
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False
