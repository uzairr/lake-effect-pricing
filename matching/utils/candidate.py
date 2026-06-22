"""Helpers for normalizing scraped candidate dicts for matching."""

from __future__ import annotations

from prices.parsers.identifiers import merge_identifiers


def all_identifiers(candidate: dict) -> list[str]:
    """Collect every identifier a site may attach to a scraped product."""
    scalar_fields = (
        'sku',
        'mpn',
        'model_number',
        'asin',
        'item_number',
        'web_id',
    )
    extras = [str(candidate[key]) for key in scalar_fields if candidate.get(key)]
    return merge_identifiers(candidate.get('identifiers'), extras)
