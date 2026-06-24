"""Wayfair URL normalization for fetches."""

from __future__ import annotations

from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

# Ad / tracking query params that trigger heavier bot checks on PDP URLs.
WAYFAIR_STRIP_QUERY_PARAMS = frozenset({
    'auctionid',
    'trackingid',
    'adtypeid',
    'refid',
    'experiencetype',
    'position',
})

# Variant option id — keep when present.
WAYFAIR_KEEP_QUERY_PARAMS = frozenset({
    'piid',
})


def canonical_wayfair_url(url: str) -> str:
    """
    Strip sponsored-tracking query params from PDP URLs while keeping variant ids.

    Listing/search URLs are returned unchanged.
    """
    parsed = urlparse(url)
    if '/pdp/' not in parsed.path.lower():
        return url

    query = parse_qs(parsed.query, keep_blank_values=False)
    kept: dict[str, str] = {}
    for key, values in query.items():
        lowered = key.lower()
        if lowered in WAYFAIR_KEEP_QUERY_PARAMS and values:
            kept[key] = values[0]
        elif lowered in WAYFAIR_STRIP_QUERY_PARAMS:
            continue

    new_query = urlencode(kept) if kept else ''
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, '', new_query, ''))
