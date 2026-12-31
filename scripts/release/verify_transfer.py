"""Check a separately retained SHA-256 before packaging a desktop build."""
from .inputs import sha


def checked_receipt(directory, expected):
    # Only run a local build whose independent receipt was retained at assembly.
    receipt = directory / "SHA256SUMS.txt"
    if sha(receipt) != expected:
        raise ValueError("Wrong build receipt")
    entries = dict(line.split("  ", 1)[::-1] for line in receipt.read_text("utf-8").splitlines())
    for name, digest in entries.items():
        path = (directory / name).resolve(strict=True)
        if not path.is_relative_to(directory) or sha(path) != digest:
            raise ValueError(f"Unexpected artifact: {name}")
    return entries
