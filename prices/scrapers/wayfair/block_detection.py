"""Wayfair bot-block heuristics (no parser dependencies)."""

WAYFAIR_BLOCK_MARKERS = (
    'px-captcha',
    'access to this page has been denied',
)
MIN_WAYFAIR_LISTING_BYTES = 200_000


def is_wayfair_blocked(html: str) -> bool:
    """Detect PerimeterX / rate-limit pages that return without product listings."""
    lowered = html.lower()
    if any(marker in lowered for marker in WAYFAIR_BLOCK_MARKERS):
        return True
    if '/pdp/' not in lowered and len(html) < MIN_WAYFAIR_LISTING_BYTES:
        return True
    return False
