"""Protected source session retirement, usable without loading an adapter or WebEngine."""
from hashlib import sha256
from threading import RLock
from pathlib import Path
import stat

from PySide6.QtCore import QSettings

from qonic_player.bootstrap.extension_catalog import SOURCE_OWNERS

session_lock = RLock()


def _ordinary(path, *, folder=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or (not stat.S_ISDIR(info.st_mode) if folder else
                not stat.S_ISREG(info.st_mode) or info.st_nlink != 1)):
        raise OSError("Unsafe session file")
    return True


class SessionFiles:
    """Only a registered legacy identity can name a slot. Never decode its contents here."""

    def __init__(self, root: Path, owner: str):
        source = SOURCE_OWNERS[owner]
        self.path = root / "protected-session" / (source + ".dpapi")
        key = sha256(str(self.path.resolve()).casefold().encode()).hexdigest()
        self._key = "blocked/" + key
        self._marker = root / (source + "-clear-pending")
        self.consent = self.path.with_suffix(".consent")

    def _flags(self):
        return QSettings(QSettings.NativeFormat, QSettings.UserScope, "CherryQ Studio", "Qonic Session Safety")

    def present(self):
        return _ordinary(self.path.parent, folder=True) and _ordinary(self.path)

    def pending(self):
        flags = self._flags()
        flags.sync()
        return (flags.status() != QSettings.NoError or flags.contains(self._key)
                or self._marker.exists())

    def clear(self):
        with session_lock:
            try:
                if not self.present() and not self.pending() and not _ordinary(self.consent):
                    return
            except OSError:
                pass  # Record revocation before reporting inaccessible files.
            flags = self._flags()
            flags.setValue(self._key, True)
            flags.sync()
            try:
                if not _ordinary(self._marker):
                    self._marker.touch(exist_ok=False)
            except OSError:
                pass  # The independent registry flag also blocks restoration.
            if self.present():
                self.path.unlink()
            if _ordinary(self.consent):
                self.consent.unlink()
            if _ordinary(self._marker):
                self._marker.unlink()
            flags.remove(self._key)
            flags.sync()
            if self.pending():
                raise OSError("Session cleanup pending")
