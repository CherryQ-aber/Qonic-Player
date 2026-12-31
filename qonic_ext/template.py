"""A runnable menu example with no host internals, account or network access."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

from qonic_extension_api import API_VERSION
from qonic_extension_api._manifest import parse, valid_id

# This template uses only the original menu API. Keep its reproducible package
# compatible when the development SDK adds unrelated capabilities.
_COUNTER_MIN_SDK = "1.1.0"

ICON = b'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">
  <rect width="64" height="64" rx="16" fill="#173946"/>
  <path d="M16 33v5m8-14v20m8-29v34m8-23v16m8-12v6"
        stroke="#99F2CC" fill="none" stroke-width="5" stroke-linecap="round"/>
</svg>
'''

PROGRAM = '''"""Independent SDK example. Clicking the menu records only a local counter."""
from qonic_extension_api import Context, Plugin


class Counter:
    release = None

    def register(self, context: Context) -> None:
        self.context = context
        self.path = context.storage.data / "count.txt"
        self.release = context.menu("count", "轻触计数", self.count, icon="grid")

    def activate(self) -> None:
        self.context.status("从主菜单选择「轻触计数」，查看本档案的点击次数。")

    def count(self) -> str:
        try:
            value = int(self.path.read_text("ascii"))
        except FileNotFoundError:
            value = 0
        value += 1
        draft = self.path.with_suffix(".new")
        with draft.open("x", encoding="ascii") as stream:
            stream.write(str(value))
        draft.replace(self.path)
        message = f"本档案已点击 {value} 次"
        self.context.status(message)
        return message

    def deactivate(self) -> None:
        if self.release:
            self.release()
            self.release = None

    def shutdown(self) -> None:
        self.deactivate()


def create() -> Plugin:
    return Counter()
'''


def create(directory: Path, key: str, author: str, name: str):
    if not valid_id(key) or key.startswith("qonic."):
        raise ValueError("请选择独立的第三方 ID，例如 studio.pulse")
    files = {
        "src/pulse_counter/__init__.py": b'"""Local menu counter."""\n',
        "src/pulse_counter/plugin.py": PROGRAM.encode("utf-8"),
        "resources/icon.svg": ICON,
        "resources/README.txt": "启用后在主菜单点「轻触计数」。仅保存点击次数。\n".encode("utf-8"),
    }
    doc = dict(manifestVersion=1, id=key, name="pulse_counter", displayName=name, author=author,
               description="在主菜单添加本地计数器，仅在点击时写入自己的存档。", version="1.0.0",
               category="tools", icon="resources/icon.svg", apiVersion=API_VERSION, minHostVersion="0.1.0",  # Minimum for this unchanged example.
               minSdkVersion=_COUNTER_MIN_SDK, entry="pulse_counter.plugin", capabilities=["menu", "storage"],
               activation=["onPlayerReady"], dependencies=[], optionalDependencies=[], enabledByDefault=False,
               files={key: sha256(data).hexdigest() for key, data in sorted(files.items())})
    raw = (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    parse(raw)
    directory.mkdir()
    for relative, contents in {"manifest.json": raw, **files}.items():
        path = directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(contents)
