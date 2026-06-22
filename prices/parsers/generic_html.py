import json
from collections import defaultdict

from bs4 import BeautifulSoup

from prices.parsers.base import BaseParser
from prices.parsers.identifiers import enrich_candidate
from prices.parsers.utils import absolute_url, parse_price_text

MAX_CANDIDATES = 50

TILE_SELECTORS = [
    'div.product-tile',
    'div.product-card',
    'article.product',
    'li.product',
    '[data-testid="product-card"]',
    '[data-testid="product-tile"]',
    '.ProductCard',
    '.product-pod',
    '.product-item',
    '.b-product_tile',
    '[data-product-id]',
    '[data-pid]',
]


class ConfiguredHtmlParser(BaseParser):
    """HTML search parser with site config and generic tile fallbacks."""

    site_name: str = ''
    base_url: str = ''
    extra_tile_selectors: list[str] = []

    def parse_listing(self, html: str | dict) -> list[dict]:
        if isinstance(html, dict):
            return []
        soup = BeautifulSoup(html, 'lxml')
        candidates = []
        seen_urls: set[str] = set()
        selectors = self.extra_tile_selectors + TILE_SELECTORS

        for selector in selectors:
            for tile in soup.select(selector):
                candidate = self._parse_tile(tile)
                if candidate and candidate['url'] not in seen_urls:
                    seen_urls.add(candidate['url'])
                    candidates.append(candidate)
                if len(candidates) >= MAX_CANDIDATES:
                    return candidates

        if not candidates:
            candidates.extend(self._parse_json_ld(soup, seen_urls))

        return candidates[:MAX_CANDIDATES]

    def _parse_tile(self, tile) -> dict | None:
        link = tile.select_one('a[href]')
        if not link or not link.get('href'):
            return None
        href = link['href']
        if href.startswith('#') or 'javascript:' in href:
            return None

        title_el = (
            tile.select_one('h2, h3, h4, .product-title, .product-name, [class*="title"]')
            or link
        )
        title = title_el.get_text(' ', strip=True)
        if not title or len(title) < 3:
            return None

        price_el = tile.select_one(
            '[class*="price"], [data-testid*="price"], .sales .value, .b-price'
        )
        price = parse_price_text(price_el.get_text()) if price_el else None
        if price is None:
            price = parse_price_text(tile.get_text(' ', strip=True))
        if price is None:
            return None

        url = absolute_url(href, self.base_url)
        sku = (
            tile.get('data-product-id')
            or tile.get('data-pid')
            or tile.get('data-sku')
            or tile.get('data-mpn')
            or tile.get('data-model')
            or None
        )
        return enrich_candidate(
            {'title': title, 'price': price, 'url': url, 'sku': sku},
            element=tile,
        )

    def _parse_json_ld(self, soup: BeautifulSoup, seen_urls: set[str]) -> list[dict]:
        candidates = []
        for script in soup.select('script[type="application/ld+json"]'):
            if not script.string:
                continue
            try:
                payload = json.loads(script.string)
            except json.JSONDecodeError:
                continue
            items = []
            if isinstance(payload, dict) and payload.get('@type') == 'ItemList':
                items = payload.get('itemListElement', [])
            elif isinstance(payload, list):
                for entry in payload:
                    if isinstance(entry, dict) and entry.get('@type') == 'ItemList':
                        items.extend(entry.get('itemListElement', []))
            for entry in items:
                if not isinstance(entry, dict):
                    continue
                item = entry.get('item') if isinstance(entry.get('item'), dict) else entry
                url = item.get('url') or entry.get('url')
                if not url:
                    continue
                url = absolute_url(url, self.base_url)
                if url in seen_urls:
                    continue
                seen_urls.add(url)
                offers = item.get('offers') or {}
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                price = parse_price_text(str(offers.get('price', '')))
                if price is None:
                    continue
                candidates.append(enrich_candidate({
                    'title': item.get('name', title_from_url(url)),
                    'price': price,
                    'url': url,
                    'sku': item.get('sku') or item.get('mpn') or item.get('model'),
                    'mpn': item.get('mpn'),
                    'model_number': item.get('model'),
                }))
                if len(candidates) >= MAX_CANDIDATES:
                    return candidates
        return candidates

    def parse_detail(self, html: str | dict) -> dict:
        if isinstance(html, dict):
            return self._empty_detail()
        soup = BeautifulSoup(html, 'lxml')
        title_el = soup.select_one('h1')
        title = title_el.get_text(' ', strip=True) if title_el else ''

        price_el = soup.select_one(
            '[class*="price"], [itemprop="price"], .sales .value, .b-product_price'
        )
        price = parse_price_text(price_el.get_text()) if price_el else 0.0

        sku_el = soup.select_one('[data-sku], [data-pid], [data-product-id]')
        sku = None
        if sku_el:
            sku = sku_el.get('data-sku') or sku_el.get('data-pid') or sku_el.get('data-product-id')

        canonical = soup.select_one('link[rel="canonical"]')
        url = canonical['href'] if canonical and canonical.get('href') else ''

        desc_el = soup.select_one(
            '[class*="description"], .product-description, .b-product_long_description'
        )
        description = desc_el.get_text('\n', strip=True) if desc_el else ''

        og_image = soup.select_one('meta[property="og:image"]')
        images = [og_image['content']] if og_image and og_image.get('content') else []

        return {
            'title': title,
            'price': float(price or 0),
            'url': url,
            'sku': sku,
            'description': description,
            'availability': '',
            'images': images,
        }

    def _empty_detail(self) -> dict:
        return {
            'title': '',
            'price': 0.0,
            'url': '',
            'sku': None,
            'description': '',
            'availability': '',
            'images': [],
        }


def title_from_url(url: str) -> str:
    slug = url.rstrip('/').rsplit('/', 1)[-1]
    return slug.replace('-', ' ').title()


def merge_detail_with_match(detail: dict, match: dict) -> dict:
    merged = {**detail}
    merged['url'] = match.get('url') or detail.get('url', '')
    if match.get('title'):
        merged['title'] = match['title']
    if match.get('price') is not None:
        merged['price'] = match['price']
    if match.get('sku'):
        merged['sku'] = match['sku']
    if match.get('identifiers'):
        merged['identifiers'] = match['identifiers']
    return merged
