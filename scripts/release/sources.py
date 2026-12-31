"""Retrieve a locked upstream source archive for review. Nothing is extracted or executed."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit

from .fetch import ROOT, acquire


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", nargs="?", help="Exact distribution==version from dependencies/source.json")
    parser.add_argument("--cache", type=Path, default=ROOT / "build/upstream-source")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    records = json.loads((ROOT / "dependencies/source.json").read_bytes())
    if not args.package:
        for name, spec in records.items():
            print(name, "SHA-256" if "sha256" in spec else spec.get("index", spec.get("url")))
        return
    spec = records.get(args.package)
    if not spec:
        parser.error("Provide an exact package name. Omit the argument to list sources.")
    if "sha256" not in spec:
        parser.error("Review this source manually: " + spec.get("index", spec.get("url")))
    folder = args.cache.absolute()
    if folder.resolve() != folder:
        raise ValueError("Use an ordinary local cache")
    folder.mkdir(parents=True, exist_ok=True)
    name = Path(urlsplit(spec["url"]).path).name
    if args.package.startswith("madmom=="):
        name = "madmom.zip"
    path = acquire(folder, args.offline, (name, spec))
    print(spec["sha256"], path)


if __name__ == "__main__":
    main()
