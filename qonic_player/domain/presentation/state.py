from enum import Enum


class AppSurface(str, Enum):
    HOME = "home"
    LIBRARY = "library"
    SETTINGS = "settings"
    QUEUE = "queue"
    PLAYLIST = "playlist"
    ALBUM = "album"
    ARTIST = "artist"


class SurfaceTransitionState(str, Enum):
    CLOSED = "closed"
    OPENING = "opening"
    OPEN = "open"
    CLOSING = "closing"


class ImmersiveInteractionState(str, Enum):
    CENTERED = "centered"
    CONTEXT_OPEN = "context_open"
