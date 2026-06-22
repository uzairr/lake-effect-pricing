import re
from dataclasses import dataclass

import requests
from django.conf import settings

SERPAPI_BASE = 'https://serpapi.com/search'
ASIN_RE = re.compile(r'/dp/([A-Z0-9]{10})', re.I)
SERPAPI_PLACEHOLDER = 'your-serpapi-api-key-here'
REQUEST_TIMEOUT = (10, 30)


@dataclass(frozen=True)
class SerpApiResult:
    payload: dict
    search_metadata: dict


def _get_api_key() -> str:
    key = (settings.SERPAPI_API_KEY or '').strip()
    if not key or key == SERPAPI_PLACEHOLDER:
        raise ValueError(
            'SERPAPI_API_KEY is not configured. Set a valid key in .env for amazon.com scraping.'
        )
    return key


def search_amazon(query: str, page: int = 1) -> SerpApiResult:
    """Amazon search via SerpAPI. Returns organic_results JSON."""
    params = {
        'engine': 'amazon',
        'amazon_domain': 'amazon.com',
        'k': query,
        'page': page,
        'api_key': _get_api_key(),
    }
    response = requests.get(SERPAPI_BASE, params=params, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    if payload.get('error'):
        raise RuntimeError(f'SerpAPI error: {payload["error"]}')
    return SerpApiResult(
        payload=payload,
        search_metadata=payload.get('search_metadata', {}),
    )


def get_amazon_product(asin: str) -> SerpApiResult:
    """Fetch a single Amazon product by ASIN via SerpAPI."""
    params = {
        'engine': 'amazon_product',
        'amazon_domain': 'amazon.com',
        'asin': asin,
        'api_key': _get_api_key(),
    }
    response = requests.get(SERPAPI_BASE, params=params, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    if payload.get('error'):
        raise RuntimeError(f'SerpAPI error: {payload["error"]}')
    return SerpApiResult(
        payload=payload,
        search_metadata=payload.get('search_metadata', {}),
    )


def extract_asin(url: str) -> str | None:
    if not url:
        return None
    match = ASIN_RE.search(url)
    if match:
        return match.group(1).upper()
    if re.fullmatch(r'[A-Z0-9]{10}', url.strip(), re.I):
        return url.strip().upper()
    return None
