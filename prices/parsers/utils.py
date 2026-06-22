import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urljoin

PRICE_RE = re.compile(r'[\d,]+\.?\d*')


def parse_price_text(raw: str) -> float | None:
    if not raw:
        return None
    match = PRICE_RE.search(raw.replace(',', ''))
    if not match:
        return None
    try:
        return float(Decimal(match.group()))
    except (InvalidOperation, ValueError):
        return None


def absolute_url(url: str, base_url: str) -> str:
    if url.startswith('http'):
        return url
    return urljoin(base_url.rstrip('/') + '/', url.lstrip('/'))
