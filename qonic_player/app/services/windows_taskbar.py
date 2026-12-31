"""Windows thumbnail controls. No playback or library state is owned here."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import logging

from PySide6.QtCore import QTimer, QUrl, Qt
from PySide6.QtGui import QImage, QImageReader

from .windows_taskbar_native import (
    BUTTON_BASE, Shell, THBN_CLICKED, THEME_MESSAGES, WM_COMMAND, WM_DWMSENDICONICTHUMBNAIL,
)

LOGGER = logging.getLogger(__name__)


def buttons(player, library):
    playing = player.playbackState == "正在播放"
    can_like = player.hasTrack and library.currentTrackCanFavorite
    liked = can_like and library.currentTrackFavorite
    return (
        ("previous", "上一首", player.canGoPrevious),
        ("pause" if playing else "play", "暂停" if playing else "播放", player.hasTrack),
        ("next", "下一首", player.canGoNext),
        ("liked" if liked else "heart", ("取消喜欢" if liked else "喜欢") if can_like
         else "仅本地音乐库歌曲可收藏", can_like),
    )


def _read_cover(path):
    reader = QImageReader(path)
    size = reader.size()
    if size.isEmpty() or size.width() * size.height() > 32_000_000:
        return QImage()
    reader.setScaledSize(size.scaled(512, 512, Qt.KeepAspectRatio))
    return reader.read()


class WindowsTaskbar:
    def __init__(self, window, player, library, covers=None):
        self.window = window
        self.player, self.library, self.covers = player, library, covers
        self.hwnd = int(window.winId())
        self.shell = Shell(self.hwnd)
        self.registered = False
        self.last_buttons = None
        self.fallback = window.icon().pixmap(256).toImage()
        self.image = self.fallback
        self.cover_key = None
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="taskbar-cover")
        self.pending = None
        self.timer = QTimer()
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        self.signals = (player.trackChanged, player.playbackStateChanged, player.queuePlaybackChanged,
                        library.currentFavoriteChanged, library.currentArtworkChanged, window.visibleChanged)
        for signal in self.signals:
            signal.connect(self.schedule)
        try:
            self.shell.listen(self._message)
        except Exception:
            self.close()
            raise
        self.schedule()

    def schedule(self, *_):
        if self.shell:
            self.timer.start(0)

    def refresh(self):
        if not self.shell or not self.window.isVisible():
            return
        try:
            state = buttons(self.player, self.library)
            if state != self.last_buttons or not self.registered:
                if self.shell.buttons(state, update=self.registered):
                    self.registered = True
                    self.last_buttons = state
            self._refresh_cover()
        except Exception:
            LOGGER.warning("Taskbar preview update failed", exc_info=True)

    def _refresh_cover(self):
        url = self.library.currentArtworkUrl if self.player.hasTrack else ""
        key = (self.player.currentTrackId, url)
        if key != self.cover_key:
            self.cover_key = key
            self.image = self.fallback
            if self.pending:
                self.pending.cancel()
                self.pending = None
            if url.startswith("image://sessionart/") and self.covers is not None:
                image = self.covers.requestImage(url.split("/")[-1], None, None)
                if not image.isNull():
                    self.image = image
            elif QUrl(url).isLocalFile():
                self.pending = self.pool.submit(_read_cover, QUrl(url).toLocalFile())
            self.shell.invalidate()
        if self.pending:
            if not self.pending.done():
                self.timer.start(40)
                return
            done, self.pending = self.pending, None
            image = done.result()
            if not image.isNull():
                self.image = image
                self.shell.invalidate()

    def _dispatch(self, index):
        if not self.shell or not self.window.isVisible():
            return
        player = self.player
        if not buttons(player, self.library)[index][2]:
            return
        if index == 3:
            self.library.toggleFavorite(player.currentTrackId)
        else:
            (player.previous, player.togglePlayback, player.next)[index]()

    def _message(self, message, wp, lp):
        if not self.shell:
            return False
        if message == self.shell.created:
            # Explorer creates a fresh button after a tray restore or shell restart.
            self.registered = False
            self.schedule()
        elif message in THEME_MESSAGES:
            self.last_buttons = None
            self.schedule()
        elif message == WM_DWMSENDICONICTHUMBNAIL:
            return self.shell.thumbnail(self.image, min((lp >> 16) & 0xffff, lp & 0xffff))
        elif message == WM_COMMAND and (wp >> 16) == THBN_CLICKED:
            index = (wp & 0xffff) - BUTTON_BASE
            if self.registered and 0 <= index < 4:
                track = self.player.currentTrackId
                QTimer.singleShot(0, lambda: self._dispatch(index) if self.shell and
                                  track == self.player.currentTrackId else None)
                return True
        return False

    def close(self):
        if not self.shell:
            return
        self.timer.stop()
        for signal in self.signals:
            signal.disconnect(self.schedule)
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.shell.close()
        self.shell = None
