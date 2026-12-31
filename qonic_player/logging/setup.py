import logging

_configured = False


def configure_logging(level: int = logging.INFO) -> bool:
    """Configure process logging once and leave business behavior untouched."""

    global _configured
    if _configured:
        return False
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    _configured = True
    return True
