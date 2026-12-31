"""Load verified Python bytes without importing from the cwd, editable installs or pyc."""
from __future__ import annotations

from importlib import import_module
from importlib.util import spec_from_loader
import sys
from threading import RLock

from .manifest import Manifest

_lock = RLock()
_loaded: dict[str, str] = {}


def different_generation(key: str, digest: str) -> bool:
    return key in _loaded and _loaded[key] != digest


class VerifiedCode:
    """A private package per reviewed generation. Only relative imports can resolve within it."""

    def __init__(self, manifest: Manifest, digest: str, payload: dict[str, bytes]):
        self._name, self._entry = manifest.entry.split(".")
        self._prefix = "_qonic_ext_" + digest
        self._pending = payload
        self._id, self._digest = manifest.id, digest

    def _file(self, name: str):
        suffix = name.removeprefix(self._prefix).replace(".", "/")
        base = "src/" + self._name + suffix
        return base + "/__init__.py" if base + "/__init__.py" in self._pending else base + ".py"

    def find_spec(self, fullname, path=None, target=None):
        if fullname != self._prefix and not fullname.startswith(self._prefix + "."):
            return None
        filename = self._file(fullname)
        if filename not in self._pending:
            raise ModuleNotFoundError("Module not in extension manifest", name=fullname)
        return spec_from_loader(fullname, self, is_package=filename.endswith("/__init__.py"))

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        filename = self._file(module.__name__)
        source = self._pending[filename]
        origin = f"<extension/{self._id}/{filename}>"
        module.__file__ = origin
        # The source is from the installation verifier, never free text in a manifest.
        exec(compile(source, origin, "exec", dont_inherit=True), module.__dict__)

    def create(self):
        with _lock:
            if different_generation(self._id, self._digest):
                raise RuntimeError("Extension update needs a restart")
            for name, module in sys.modules.copy().items():
                if name == self._prefix or name.startswith(self._prefix + "."):
                    origin = getattr(module, "__loader__", None)
                    if not isinstance(origin, VerifiedCode) or origin._digest != self._digest:
                        raise ImportError("Conflicting module origin")
            _loaded[self._id] = self._digest
            sys.meta_path.insert(0, self)
        entry = import_module(self._prefix + "." + self._entry)
        return entry.create()

    def close(self):
        with _lock:
            if self in sys.meta_path:
                sys.meta_path.remove(self)
            # Imported definitions can remain resident. Never force-unload Python modules.
            self._pending = {}
