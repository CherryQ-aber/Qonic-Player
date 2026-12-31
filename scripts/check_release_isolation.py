"""Verify staged sources or a sealed Windows application. Never builds or installs it."""
import argparse
from filecmp import cmp
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
_FORBIDDEN = ("diagnosticsexport", "private_data", "sample_data",
              "debug_console", "developer_only", "personal-settings")
_REQUIRED = ("main.py", "qml/App.qml", "qonic_player/bootstrap/application.py")
_QML_FILES = {".qml", ".js", ".svg", ".png", ".qsb", ".frag", ".glsl", ".vert"}


def allowed(path: Path) -> bool:
    """Only the first-party source and Qt assets, before adding system dependencies."""
    name = path.as_posix().lower()
    if (path.is_absolute() or not path.parts or ".." in path.parts
            or any(term in name for term in _FORBIDDEN)
            or any(part.startswith(".") or part.lower() in ("tests", "__pycache__") for part in path.parts)):
        return False
    if name in ("main.py", "qml/shaders/manifest.json"):
        return True
    return (path.parts[0] in ("qonic_player", "qonic_extension_api") and path.suffix == ".py"
            or path.parts[0] == "qml" and path.suffix in _QML_FILES)


def runtime_sources():
    yield Path("main.py")
    for package in ("qml", "qonic_player", "qonic_extension_api"):
        for path in (ROOT / package).rglob("*"):
            relative = path.relative_to(ROOT)
            if path.is_file() and allowed(relative):
                yield relative


def inspect_projection(payload: Path):
    """Verify exact source membership and report every development reference by file."""
    if not payload.is_dir() or payload.is_symlink() or getattr(payload, "is_junction", lambda: False)():
        raise ValueError("Expected a first-party staging directory")
    expected = set(runtime_sources())
    found = set()
    references = set()
    for path in payload.rglob("*"):
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise ValueError("Unexpected link in first-party payload")
        if path.is_dir():
            continue
        relative = path.relative_to(payload)
        if relative not in expected or not allowed(relative):
            raise ValueError("Unknown or development-only payload entry")
        if path.suffix not in (".qsb", ".png"):
            text = path.read_text("utf-8").lower()
            references.update((relative.as_posix(), term) for term in _FORBIDDEN if term in text)
        if not cmp(path, ROOT / relative, shallow=False):
            raise ValueError("Payload is not the reviewed first-party source")
        found.add(relative)
    if found != expected or not all(Path(item) in found for item in _REQUIRED):
        raise ValueError("Incomplete application payload")
    return len(found), references


def verify(payload: Path):
    """The release gate rejects all development references, including known dependencies."""
    count, references = inspect_projection(payload)
    if references:
        raise ValueError("Production file references development code or data: "
                         + ", ".join(sorted({name for name, _ in references})))
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payload", type=Path, help="First-party stage or complete desktop directory")
    parser.add_argument("--desktop-sha256", help="Expected files.json SHA-256 from the separate build receipt")
    args = parser.parse_args()
    if args.desktop_sha256 is None:
        print(f"Checked {verify(args.payload)} first-party files")
    else:
        if not __package__:
            import sys
            sys.path.insert(0, str(ROOT))
        from scripts.release.verify import verify_desktop
        print(f"Checked {verify_desktop(args.payload, args.desktop_sha256)} desktop files")
