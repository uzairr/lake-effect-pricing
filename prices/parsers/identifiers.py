"""Extract site-specific product identifiers from scraped listing tiles."""

from __future__ import annotations

import re

from bs4 import Tag

IDENTIFIER_LABEL_PATTERNS = (
    re.compile(
        r'(?i)\bmodel\s*(?:number|no\.?|#)?\s*[:\-]?\s*'
        r'([A-Za-z0-9][A-Za-z0-9\-_/\.]{2,30})'
    ),
    re.compile(
        r'(?i)\bitem\s*(?:number|no\.?|#)?\s*[:\-]?\s*'
        r'([A-Za-z0-9][A-Za-z0-9\-_/\.]{2,30})'
    ),
    re.compile(r'(?i)\bitem\s*:\s*([A-Za-z0-9][A-Za-z0-9\-_/\.]{2,30})'),
    re.compile(r'(?i)\bmodel\s*:\s*([A-Za-z0-9][A-Za-z0-9\-_/\.]{2,30})'),
    re.compile(r'(?i)\bmpn\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9\-_/\.]{2,30})'),
    re.compile(r'(?i)\bsku\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9\-_/\.]{2,30})'),
    re.compile(
        r'(?i)\bmanufacturer\s*(?:part|model)\s*(?:number|no\.?)?\s*[:\-]?\s*'
        r'([A-Za-z0-9][A-Za-z0-9\-_/\.]{2,30})'
    ),
    re.compile(r'(?i)\bweb\s*id\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9\-_/\.]{2,30})'),
    re.compile(r'(?i)\basin\s*[:\-]?\s*([A-Z0-9]{10})'),
)

DATA_IDENTIFIER_ATTRS = (
    'data-sku',
    'data-pid',
    'data-product-id',
    'data-ext-sku',
    'data-item',
    'data-model',
    'data-model-number',
    'data-mpn',
    'data-asin',
)

URL_IDENTIFIER_PATTERNS = (
    re.compile(r'/(\d{6,8})(?:\.html|/|$)'),
)

RETAILER_ID_PREFIXES = ('qb',)


def _add_identifier(bucket: list[str], seen: set[str], value: str | None) -> None:
    val = (value or '').strip()
    if not val or val in seen:
        return
    seen.add(val)
    bucket.append(val)


def extract_identifiers_from_text(text: str) -> list[str]:
    if not text:
        return []
    found: list[str] = []
    seen: set[str] = set()
    normalized_text = re.sub(r'\s+', ' ', text)
    for pattern in IDENTIFIER_LABEL_PATTERNS:
        for match in pattern.finditer(normalized_text):
            _add_identifier(found, seen, match.group(1))
    return found


def extract_identifiers_from_url(url: str) -> list[str]:
    if not url:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for pattern in URL_IDENTIFIER_PATTERNS:
        for match in pattern.finditer(url):
            _add_identifier(found, seen, match.group(1))
    return found


def extract_identifiers_from_element(element: Tag | None) -> list[str]:
    if element is None:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for attr in DATA_IDENTIFIER_ATTRS:
        _add_identifier(found, seen, element.get(attr))
    attr_selector = ', '.join(f'[{attr}]' for attr in DATA_IDENTIFIER_ATTRS)
    for child in element.select(attr_selector)[:8]:
        for attr in DATA_IDENTIFIER_ATTRS:
            _add_identifier(found, seen, child.get(attr))
    return found


def merge_identifiers(*sources: list[str] | None) -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()
    for source in sources:
        if not source:
            continue
        for value in source:
            _add_identifier(merged, seen, value)
    return merged


def choose_primary_identifier(identifiers: list[str]) -> str | None:
    """Prefer manufacturer model numbers over retailer-internal web IDs."""
    if not identifiers:
        return None

    def score(ident: str) -> int:
        lower = ident.lower()
        if lower.startswith(RETAILER_ID_PREFIXES) and len(lower) <= 12:
            return 1
        if re.match(r'^[A-Za-z]{1,4}[\d\-][\w\-]{2,}$', ident):
            return 4
        if re.match(r'^\d{6,8}$', ident):
            return 3
        if re.match(r'^[A-Z0-9]{10}$', ident):
            return 2
        return 0

    return max(identifiers, key=score)


def enrich_candidate(candidate: dict, element: Tag | None = None) -> dict:
    """
    Add `identifiers` to a listing candidate and set `sku` to the best catalog-like id.
    Keeps all site-specific numbers for exact matching against client model.
    """
    url = candidate.get('url', '')
    title = candidate.get('title', '')
    tile_text = element.get_text(' ', strip=True) if element is not None else title
    extra_fields = [
        candidate.get('sku'),
        candidate.get('mpn'),
        candidate.get('model_number'),
        candidate.get('asin'),
    ]
    identifiers = merge_identifiers(
        candidate.get('identifiers'),
        extract_identifiers_from_element(element),
        extract_identifiers_from_text(tile_text),
        extract_identifiers_from_url(url),
        [str(value) for value in extra_fields if value],
    )
    candidate['identifiers'] = identifiers
    candidate['sku'] = choose_primary_identifier(identifiers) or candidate.get('sku')
    if not candidate.get('manufacturer'):
        from matching.utils.preprocessor import infer_manufacturer_from_url

        inferred = infer_manufacturer_from_url(url)
        if inferred:
            candidate['manufacturer'] = inferred
    return candidate
