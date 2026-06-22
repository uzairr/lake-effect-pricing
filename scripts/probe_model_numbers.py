#!/usr/bin/env python3
"""Probe 9 competitor sites: fetch a sample product page and detect model numbers."""

from __future__ import annotations

import json
import re
import sys
import time
from dataclasses import dataclass, asdict
from html import unescape
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
    ),
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.9',
}

SITES = [
    {
        'name': 'oldbrickfurniture.com',
        'search_url': 'https://www.oldbrickfurniture.com/search?q=ashley+ottoman',
        'base_url': 'https://www.oldbrickfurniture.com',
        'link_selectors': ['div.catalogItem a[href]', 'a[href*="/product/"]', 'a[href]'],
    },
    {
        'name': 'sofasandsectionals.com',
        'search_url': 'https://www.sofasandsectionals.com/search?type=product&q=sectional',
        'base_url': 'https://www.sofasandsectionals.com',
        'link_selectors': ['.product-card a[href]', 'a[href*="/products/"]', 'a[href]'],
    },
    {
        'name': 'homemakers.com',
        'search_url': 'https://www.homemakers.com/search?q=ashley+ottoman',
        'base_url': 'https://www.homemakers.com',
        'link_selectors': ['a.b-product_tile-link', 'a[href*=".html"]', 'a[href]'],
    },
    {
        'name': '1stopbedrooms.com',
        'search_url': 'https://www.1stopbedrooms.com/catalogsearch/result/?q=ashley+ottoman',
        'base_url': 'https://www.1stopbedrooms.com',
        'link_selectors': ['a.product-item-link', 'a[href*="bedrooms"]', 'a[href]'],
    },
    {
        'name': 'raymourflanigan.com',
        'search_url': 'https://www.raymourflanigan.com/search?term=sofa',
        'base_url': 'https://www.raymourflanigan.com',
        'link_selectors': ['a[href*="/p/"]', 'a[data-testid*="product"]', 'a[href]'],
    },
    {
        'name': 'ashleyfurniture.com',
        'search_url': 'https://www.ashleyfurniture.com/search/?q=ottoman',
        'base_url': 'https://www.ashleyfurniture.com',
        'link_selectors': ['a[href*="/p/"]', 'a.product-card', 'a[href]'],
    },
    {
        'name': 'homedepot.com',
        'search_url': 'https://www.homedepot.com/s/ottoman',
        'base_url': 'https://www.homedepot.com',
        'link_selectors': ['a[href*="/p/"]', 'a[href*="/b/"]', 'a[href]'],
    },
    {
        'name': 'wayfair.com',
        'search_url': 'https://www.wayfair.com/keyword.php?keyword=ottoman',
        'base_url': 'https://www.wayfair.com',
        'link_selectors': ['a[href*="/pdp/"]', 'a.ProductCard', 'a[href]'],
    },
    {
        'name': 'amazon.com',
        'search_url': 'https://www.amazon.com/s?k=ashley+ottoman',
        'base_url': 'https://www.amazon.com',
        'link_selectors': ['a.a-link-normal.s-line-clamp-2', 'a[href*="/dp/"]', 'a[href]'],
    },
]

MODEL_LABEL_PATTERNS = [
    r'(?i)\bmodel\s*(?:number|no\.?|#)?\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9\-_/\.]{2,30})',
    r'(?i)\bitem\s*(?:number|no\.?|#)?\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9\-_/\.]{2,30})',
    r'(?i)\bsku\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9\-_/\.]{2,30})',
    r'(?i)\bmanufacturer\s*(?:part|model)\s*(?:number|no\.?)?\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9\-_/\.]{2,30})',
    r'(?i)\bweb\s*id\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9\-_/\.]{2,30})',
    r'(?i)\bproduct\s*(?:code|id)\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9\-_/\.]{2,30})',
]

DATA_ATTRS = [
    'data-pid', 'data-sku', 'data-product-id', 'data-ext-sku', 'data-item',
    'data-model', 'data-model-number', 'data-mpn',
]


@dataclass
class ProbeResult:
    site: str
    fetch_status: str
    product_url: str | None
    product_title: str | None
    has_model_number: bool
    model_evidence: list[str]
    listing_sku_attrs: list[str]
    notes: str


def fetch(url: str, timeout: int = 25) -> tuple[int | None, str, str | None]:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        return resp.status_code, resp.text, None
    except requests.RequestException as exc:
        return None, '', str(exc)


def pick_product_url(soup: BeautifulSoup, base_url: str, selectors: list[str]) -> str | None:
    seen: set[str] = set()
    base_host = urlparse(base_url).netloc

    for selector in selectors:
        for link in soup.select(selector):
            href = link.get('href')
            if not href or href.startswith('#') or 'javascript:' in href:
                continue
            full = urljoin(base_url, href)
            host = urlparse(full).netloc
            if base_host not in host:
                continue
            path = urlparse(full).path.lower()
            if any(skip in path for skip in ('/cart', '/login', '/account', '/search', '/help')):
                continue
            if full in seen:
                continue
            seen.add(full)
            text = link.get_text(' ', strip=True)
            if len(text) >= 5 or '/dp/' in full or '/p/' in full or '.html' in full:
                return full
    return None


def json_ld_skus(soup: BeautifulSoup) -> list[str]:
    found: list[str] = []
    for script in soup.select('script[type="application/ld+json"]'):
        if not script.string:
            continue
        try:
            payload = json.loads(script.string)
        except json.JSONDecodeError:
            continue

        def walk(obj):
            if isinstance(obj, dict):
                sku = obj.get('sku') or obj.get('mpn') or obj.get('model')
                if sku and isinstance(sku, str):
                    found.append(f'json-ld:{sku}')
                for value in obj.values():
                    walk(value)
            elif isinstance(obj, list):
                for item in obj:
                    walk(item)

        walk(payload)
    return found


def scan_model_evidence(html: str, soup: BeautifulSoup) -> tuple[list[str], list[str]]:
    evidence: list[str] = []
    listing_attrs: list[str] = []

    for attr in DATA_ATTRS:
        for el in soup.select(f'[{attr}]')[:5]:
            val = el.get(attr, '').strip()
            if val:
                listing_attrs.append(f'{attr}={val}')

    for attr in DATA_ATTRS:
        val = soup.get(attr)
        if val:
            listing_attrs.append(f'<html {attr}={val}>')

    text = soup.get_text(' ', strip=True)
    text = re.sub(r'\s+', ' ', text)

    for pattern in MODEL_LABEL_PATTERNS:
        for match in re.finditer(pattern, text):
            evidence.append(f'label:{match.group(0)[:80]}')

    for sku in json_ld_skus(soup):
        evidence.append(sku)

    # URL numeric model segments common on furniture sites
    for match in re.finditer(r'/(\d{6,8})(?:\.html|/)', html):
        evidence.append(f'url-segment:{match.group(1)}')

    # Ashley-style 7-digit model in page
    for match in re.finditer(r'\b(1\d{6}|2\d{6}|3\d{6})\b', text):
        evidence.append(f'numeric-model:{match.group(1)}')

    # dedupe preserve order
    seen: set[str] = set()
    deduped: list[str] = []
    for item in evidence + listing_attrs:
        if item not in seen:
            seen.add(item)
            deduped.append(item)

    return deduped[:12], listing_attrs[:8]


def probe_site(site: dict) -> ProbeResult:
    status, html, err = fetch(site['search_url'])
    if err:
        return ProbeResult(
            site=site['name'], fetch_status=f'error: {err}', product_url=None,
            product_title=None, has_model_number=False, model_evidence=[],
            listing_sku_attrs=[], notes='Search fetch failed',
        )

    if status != 200 or len(html) < 500:
        return ProbeResult(
            site=site['name'], fetch_status=f'HTTP {status}', product_url=None,
            product_title=None, has_model_number=False, model_evidence=[],
            listing_sku_attrs=[], notes=f'Search returned {len(html)} bytes — likely bot block or empty',
        )

    soup = BeautifulSoup(html, 'lxml')
    product_url = pick_product_url(soup, site['base_url'], site['link_selectors'])

    if not product_url:
        listing_evidence, listing_attrs = scan_model_evidence(html, soup)
        return ProbeResult(
            site=site['name'], fetch_status=f'HTTP {status}', product_url=None,
            product_title=None,
            has_model_number=bool(listing_evidence),
            model_evidence=listing_evidence,
            listing_sku_attrs=listing_attrs,
            notes='No product link found on search page; scanned listing only',
        )

    time.sleep(1.5)
    p_status, p_html, p_err = fetch(product_url)
    if p_err or p_status != 200 or len(p_html) < 500:
        return ProbeResult(
            site=site['name'],
            fetch_status=f'search={status}, product={p_status or p_err}',
            product_url=product_url,
            product_title=None,
            has_model_number=False,
            model_evidence=[],
            listing_sku_attrs=[],
            notes='Product page fetch failed or blocked',
        )

    p_soup = BeautifulSoup(p_html, 'lxml')
    title_el = p_soup.select_one('h1, .product-title, [data-testid="product-title"]')
    title = title_el.get_text(' ', strip=True) if title_el else None
    evidence, attrs = scan_model_evidence(p_html, p_soup)

    has_model = bool(evidence)
    return ProbeResult(
        site=site['name'],
        fetch_status=f'search={status}, product={p_status}',
        product_url=product_url,
        product_title=title,
        has_model_number=has_model,
        model_evidence=evidence,
        listing_sku_attrs=attrs,
        notes='OK' if has_model else 'No model/SKU evidence found on product page',
    )


def main() -> int:
    results = []
    for site in SITES:
        print(f"Probing {site['name']}...", file=sys.stderr)
        results.append(probe_site(site))
        time.sleep(2)

    print(json.dumps([asdict(r) for r in results], indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
