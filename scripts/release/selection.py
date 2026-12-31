"""Choose the runtime subset of the installed distributions."""
from pathlib import Path
import hashlib

ROOT = Path(__file__).resolve().parents[2]
MODEL = "8c328b45f59d8dd3dff219253ff6a8d6482be57d0133a29140e2febbf8eb8331"
SOURCE = "https://raw.githubusercontent.com/spdx/license-list-data/main/text/"
LICENSES = {
    "GPL-2.0-only.txt": "aaf135472f81c5b4a0dca9367e5bb5e9750032b5bebe5442b36e4c0a47430df3",
    "GPL-3.0-only.txt": "fb981668c18a279e285fc4d83fba1e836cc84dd4daa73c9697d3cfd2d8aca6e0",
    "LGPL-2.1-only.txt": "5749785c8bdefafcb5d798270ed0a967036fe2ca63dcedade1627565dfef81d2",
    "LGPL-3.0-only.txt": "996af0513df21f7496288951c41428a03c174e9e4a9d63665c57d670f845ccb1",
}


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def qt_file(path):
    parts = path.parts
    if len(parts) == 2:
        if path.suffix == ".pyd":
            return path.stem in {"Qt" + m for m in (
                "Core Gui Widgets Multimedia Network Qml Quick QuickControls2 Svg OpenGL OpenGLWidgets "
                "PrintSupport WebChannel WebEngineCore WebEngineWidgets QuickWidgets Test").split()}
        if path.name.startswith("Qt6"):
            return path.suffix == ".dll" and path.name[3:].startswith((
                "Core", "Gui", "Widgets", "Multimedia", "Network", "OpenGL", "Pdf", "Positioning",
                "PrintSupport", "Qml", "Quick", "ShaderTools", "Svg", "WebChannel", "WebEngine",
                "WebSockets", "Xml", "Sql", "Labs", "Concurrent", "Test", "DBus")) and not path.name.startswith(
                    ("Qt6Quick3D", "Qt6QuickTest", "Qt6QmlCompiler"))
        return path.suffix in (".dll", ".py") or path.name == "QtWebEngineProcess.exe"
    if parts[1] == "qml":
        return parts[2] in ("Qt", "Qt5Compat", "QtCore", "QtQml", "QtQuick", "QtNetwork") and not (
            {"VirtualKeyboard", "Pdf", "Scene2D", "Scene3D", "tooling"} & set(parts))
    if parts[1] == "plugins":
        return parts[2] in ("platforms", "imageformats", "iconengines", "multimedia", "networkinformation",
                            "styles", "tls", "vectorimageformats")
    return parts[1] in ("translations", "resources", "support") and ".debug." not in path.name


def include(path):
    if ".." in path.parts or path.is_absolute() or set(path.parts) & {
            "__pycache__", "tests", "test", "benchmarks", "examples", "include", "share", "Scripts", "testdata"}:
        return False
    if path.name in ("direct_url.json", "RECORD", "INSTALLER", "REQUESTED", "conftest.py"):
        return False
    if path.name.startswith("test_") and path.suffix == ".py":
        return False
    # Exclude standalone fixtures and datasets, not public testing APIs that
    # scientific packages also import during normal initialization.
    rel = path.as_posix()
    if rel.startswith(("sympy/parsing/autolev/test-examples/", "numpy/random/_examples/")):
        return False
    if rel.startswith(("sklearn/datasets/data/", "sklearn/datasets/images/", "sklearn/datasets/descr/")):
        return path.name == "__init__.py"
    if rel in {"pkg_resources/api_tests.txt", "numpy/ma/README.rst", "numpy/ma/API_CHANGES.txt",
               "numba/misc/cmdlang.gdb", "platformdirs/pytest_plugin.py",
               "setuptools/_vendor/typeguard/_pytest_plugin.py"}:
        return False
    if rel.startswith("torch/testing/_internal/"):
        # torch._refs, checkpoint and distributed CPU code import these directly.
        return "/".join(path.parts[3:]) in {
            "__init__.py", "common_dtype.py", "logging_tensor.py", "composite_compliance.py",
            "distributed/__init__.py", "distributed/fake_pg.py"}
    if path.suffix == ".pyd" and path.parts[0] in ("numpy", "scipy"):
        module = path.name.split(".", 1)[0]
        if module.startswith("_test_") or module.endswith("_tests") or module in ("_ctest", "_cytest"):
            return False
    # librosa's lazy loader reads these four import maps at runtime.
    if path.parts[0] == "librosa" and path.name == "__init__.pyi":
        return True
    if path.suffix.lower() in (".whl", ".pyc", ".pdb", ".lib", ".bat", ".wav", ".mp3", ".flac", ".ogg", ".mid",
                              ".pth", ".ckpt", ".ipynb", ".zip", ".tar", ".cmd", ".ps1", ".a", ".pyi"):
        return False
    if path.parts[0] == "PySide6":
        return qt_file(path)
    if path.parts[:2] == ("madmom", "models"):
        return path.name in ("LICENSE", "__init__.py")
    return path.suffix != ".exe"
