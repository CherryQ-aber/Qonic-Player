from qonic_player.playback.backends.null_backend import NullPlaybackBackend

# QtMediaBackend remains available from its concrete module. Keeping the
# package boundary Qt-free lets Core/Controller tests import NullPlaybackBackend
# without importing PySide6 as a side effect.
__all__ = ["NullPlaybackBackend"]
