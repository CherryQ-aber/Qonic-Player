"""Full desktop updates. Independent of extension discovery, accounts and playback."""


class UpdateError(ValueError):
    """Only controlled user-facing messages may cross into the UI."""


class Interrupted(Exception):
    """Pause, cancellation or normal player shutdown."""
