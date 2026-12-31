"""Public desktop identity, shared with the standalone SDK. No publishing credentials."""

PRODUCT = "Qonic Player"
DEVELOPER = "Cherry Q"
VERSION = "1.0.0"
SERIES = "Desktop"
BUILD_NUMBER = 1
CHANNEL = "stable"
PLATFORM = "windows"
ARCHITECTURE = "x64"
UPDATE_SCHEMA = 1
UPDATER_VERSION = 1
# Increment BEFORE any irreversible change to data shared with the previous release.
DATA_EPOCH = 1


def identity(revision: str) -> dict:
    """Revision identifies one build. Only VERSION participates in release ordering."""
    return dict(product=PRODUCT, version=VERSION, build=f"{SERIES}-{revision[:8]}",
                platform=PLATFORM, architecture=ARCHITECTURE, channel=CHANNEL,
                schemaVersion=UPDATE_SCHEMA, updaterVersion=UPDATER_VERSION, dataEpoch=DATA_EPOCH)
