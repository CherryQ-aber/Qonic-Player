"""Small offline checks which require neither a signed package nor a media library."""
from hashlib import sha256
import json
from pathlib import Path

import pytest

from qonic_ext import build
from qonic_extension_api import _host
from qonic_player.bootstrap.visual_shader_assets import ALL_SHADERS, shader_assets_ready
from qonic_player.updates import trust
from scripts.release import credits
from scripts.release.publish import check_config

ROOT = Path(__file__).resolve().parents[1]


def test_visual_assets():
    assert shader_assets_ready(ROOT / "qml/shaders", ALL_SHADERS)
    for name, item in json.loads((ROOT / "dependencies/artwork.json").read_bytes()).items():
        assert (ROOT / item["consumer"]).is_file()
        assert sha256((ROOT / name).read_bytes()).hexdigest() == item["sha256"]


def test_update_policy():
    assert trust.SOURCE is not None
    assert trust.REPOSITORY_ID == 1519488025
    check_config(candidate=False)
    with pytest.raises(ValueError):
        check_config(candidate=True)
    trust.SOURCE.check(trust.INDEX, "manifest")
    trust.SOURCE.check(trust.package_url(_host.VERSION), "asset")
    assert trust.package_url(_host.VERSION).startswith(f"https://github.com/{trust.REPOSITORY}/releases/download/")


def test_license_material():
    assert (ROOT / "LICENSE").read_bytes() == credits.notice("GPL-3.0-only.txt").read_bytes()
    assert len(list(credits.notices())) == len(credits.NOTICES)
    runtime = json.loads((ROOT / "scripts/release/pins.json").read_bytes())
    upstream = json.loads((ROOT / "dependencies/source.json").read_bytes())
    for group in ("player", "engine"):
        assert set(runtime[group]).issubset(upstream)


@pytest.mark.parametrize("example", ["pulse_counter", "example_music"])
def test_unsigned_example(tmp_path, example):
    _, data = build.build(ROOT / "examples/third_party" / example, refresh=False)
    output = tmp_path / "example.qonicext"
    output.write_bytes(data)
    assert build.inspect(output)
    output.write_bytes(data[:len(data) // 2])
    with pytest.raises((ValueError, RuntimeError)):
        build.inspect(output)
