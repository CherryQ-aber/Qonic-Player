"""Prepare and sign one reviewed desktop release. No network access or uploads."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from qonic_ext.signing import signer
from qonic_extension_api import _host as host
from qonic_player.updates import trust
from qonic_player.updates.bundle import identity
from qonic_player.updates.manifest import message, parse, validate, verified
from .snapshot import build_root
from .inputs import HERE
from .payload import encoded


def check_config(*, candidate=False):
    source = trust.SOURCE
    if candidate:
        if source is not None or host.CHANNEL != "stable":
            raise ValueError("Developer builds must be unbound and offline")
        return
    if host.CHANNEL not in ("stable", "preview") or host.CHANNEL == "stable" and source is None:
        raise ValueError("A stable build requires an approved public release source and publisher")
    if source is None:
        return
    from qonic_player.updates.manifest import DIGEST
    if host.CHANNEL == "stable" and source != trust.github_source(trust.REPOSITORY_ID, trust.PUBLISHER):
        raise ValueError("Expected the compiled GitHub release path and publisher")
    if not isinstance(source, trust.Source) or not DIGEST.fullmatch(source.publisher) or not source.assets:
        raise ValueError("Invalid desktop publisher pin or missing release prefix")
    source.check(source.manifest, "manifest")
    routes = [(urlsplit(source.manifest).hostname, urlsplit(source.manifest).path),
              *source.assets, *source.redirects]
    for domain, path in routes:
        if (domain not in ("github.com", "raw.githubusercontent.com", "release-assets.githubusercontent.com")
                or not path.startswith("/") or domain == "github.com" and not path.startswith(f"/{trust.REPOSITORY}/")
                or domain != "release-assets.githubusercontent.com" and len(path.strip("/").split("/")) < 3):
            raise ValueError("Expected a dedicated public GitHub release channel")


def draft(revision, size, archive_hash, manifest, unpacked):
    import json
    notes = json.loads((HERE / "notes.json").read_bytes())
    body = dict(host.identity(revision), minUpdater=host.UPDATER_VERSION,
                publishedAt=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                releaseNotes=notes, package=dict(size=size, sha256=archive_hash, filesSha256=manifest,
                                                unpackedSize=unpacked, url=""))
    return body


def sign(directory, receipt, url, key):
    from .verify_transfer import checked_receipt

    check_config()
    source = trust.SOURCE
    if source is None:
        raise ValueError("No official publisher or release channel configured")
    directory = directory.resolve(strict=True)
    if directory.parent != build_root() / "dist":
        raise ValueError("Sign a reviewed local dist output only")
    checked = checked_receipt(directory, receipt)
    archive, = [name for name in checked if name.endswith(".zip")]
    if not url.endswith("/" + archive):
        raise ValueError("Use the final release asset URL for this ZIP")
    info = identity(directory / host.PRODUCT, current=True)
    if info.get("candidate") is not False or url != trust.package_url(host.VERSION):
        raise ValueError("Rebuild the final payload with the approved publisher and asset URL")
    body = parse((directory / "update.unsigned.json").read_bytes())
    package = body["package"]
    if (not all(body[k] == info[k] for k in host.identity(""))
            or not {"update.unsigned.json", "release-notes.json"} <= checked.keys()
            or package["url"] or package["sha256"] != checked[archive]
            or package["size"] != (directory / archive).stat().st_size
            or package["filesSha256"] != checked[host.PRODUCT + "/files.json"]):
        raise ValueError("Draft, approved receipt and current product do not agree")
    package["url"] = url
    validate(body, source)
    with signer(key) as (publisher, sign_message):
        if publisher != source.publisher:
            raise ValueError("The signing identity is not the approved desktop publisher")
        raw = encoded(dict(release=body, signature=sign_message(message(body))))
    verified(raw, source)
    output = directory / "update.json"
    with output.open("xb") as stream:
        stream.write(raw)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--receipt", required=True, help="Reviewed SHA-256 of SHA256SUMS.txt")
    parser.add_argument("--url", required=True)
    parser.add_argument("--key", type=Path, required=True, help="Outside all repositories")
    args = parser.parse_args()
    print(sign(args.directory, args.receipt, args.url, args.key))


if __name__ == "__main__":
    main()
