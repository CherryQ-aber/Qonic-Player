"""Shared thumbnail budget for the library's immutable ArtworkCache files."""
from pathlib import Path
import re
from threading import Event

from PySide6.QtCore import QRect, QSize, QThread, QUrl, Slot
from PySide6.QtGui import QImage, QImageReader
from PySide6.QtQuick import QQuickImageProvider

from .thumbnail_cache import ThumbnailCache

# Only content-addressed files in the library cache. Mutable external images,
# scene assets and full-size display art continue to use native Qt file loading.
_ARTWORK = re.compile(r"[0-9a-f]{64}\.(?:jpg|png|webp|img)")


class LocalCovers(QQuickImageProvider):
    def __init__(self, directory, cache=None):
        super().__init__(QQuickImageProvider.ImageType.Image)
        # Match ArtworkCache even if Windows supplied an 8.3 launch path.
        self.directory = Path(directory).expanduser().resolve(strict=False)
        self.cache = cache or ThumbnailCache()

    @Slot(QUrl, int, result=str)
    def preview(self, source, size):
        if (not source.isLocalFile() or source.host() or source.hasQuery() or source.hasFragment()
                or not 0 < size <= 256):
            return ""
        path = Path(source.toLocalFile())
        if path.parent != self.directory or not _ARTWORK.fullmatch(path.name):
            return ""
        # List rows, sidebars and search share one size even at different widths.
        bucket = "128" if size <= 128 else "256"
        token = self.cache.lookup(("local", "", bucket + "/" + path.name))
        mode = "ready" if token else "read"
        return f"image://localcovers/{mode}/{bucket}/{path.name}"

    def _decode(self, name, edge):
        path = self.directory / name
        if path.is_symlink():
            return QImage()
        reader = QImageReader(str(path))
        size = reader.size()
        if not size.isValid() or size.isEmpty():
            return QImage()
        # CoverTile crops to a centered square. Preserve the short edge's
        # detail instead of resizing the long edge and enlarging a tiny crop.
        side = min(size.width(), size.height())
        if size.width() != size.height():
            reader.setClipRect(QRect((size.width() - side) // 2, (size.height() - side) // 2, side, side))
        if side > edge:
            reader.setScaledSize(QSize(edge, edge))
        return reader.read()

    def requestImage(self, identifier, size, requested_size):
        parts = identifier.split("/")
        if (len(parts) != 3 or parts[0] not in ("read", "ready")
                or parts[1] not in ("128", "256") or not _ARTWORK.fullmatch(parts[2])):
            return QImage()
        _, bucket, name = parts
        key = "local", "", bucket + "/" + name
        token = self.cache.lookup(key, count=False)
        # Never let an eviction race turn a GUI-thread hit into a disk read.
        if not token and not QThread.isMainThread():
            token = self.cache.load(key, lambda: self._decode(name, int(bucket)), Event())
        image = self.cache.image(token)
        if size is not None:
            size.setWidth(image.width())
            size.setHeight(image.height())
        return image
