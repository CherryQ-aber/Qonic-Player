"""Shared by the player and isolated analysis worker. Keep dependency-free."""

PAGE = 256 * 1024
MAX_ANALYSIS_SECONDS = 15 * 60
MAX_ANALYSIS_BYTES = 48 * 1024**2
# Catalog durations are rounded. The parent also verifies the actual duration.
MAX_DECODE_SECONDS = MAX_ANALYSIS_SECONDS + 1
