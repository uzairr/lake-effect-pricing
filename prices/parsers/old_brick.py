import json
import re

from bs4 import BeautifulSoup

from prices.parsers.base import BaseParser
from prices.parsers.identifiers import enrich_candidate
from prices.parsers.utils import absolute_url, parse_price_text

BASE_URL = 'https://www.oldbrickfurniture.com'
MAX_CANDIDATES = 50


def slug_sku(url: str) -> str | None:
    """Use trailing numeric segment from Knorr product URLs when present."""
    match = re.search(r'/(\d{6,})/?$', url)
    return match.group(1) if match else None


class OldBrickParser(BaseParser):
    site_name = 'oldbrickfurniture.com'

    def parse_listing(self, html: str) -> list[dict]:
        soup = BeautifulSoup(html, 'lxml')
        candidates = []
        seen_urls: set[str] = set()

        for item in soup.select('div.catalogItem'):
            candidate = self._parse_catalog_item(item)
            if candidate and candidate['url'] not in seen_urls:
                seen_urls.add(candidate['url'])
                candidates.append(candidate)
            if len(candidates) >= MAX_CANDIDATES:
                return candidates

        if not candidates:
            candidates.extend(self._parse_json_ld_item_list(soup, seen_urls))

        return candidates[:MAX_CANDIDATES]

    def _parse_catalog_item(self, item) -> dict | None:
        link = item.select_one('a[href]')
        title_el = item.select_one('p.itemName')
        price_el = item.select_one('p.itemPrice')
        if not link or not title_el:
            return None

        url = absolute_url(link['href'], BASE_URL)
        title = title_el.get_text(' ', strip=True)
        brand_el = item.select_one('p.itemBrand')
        if brand_el:
            brand = brand_el.get_text(' ', strip=True)
            if brand.lower().startswith('by '):
                title = f'{title} {brand}'

        price = parse_price_text(price_el.get_text()) if price_el else None
        if price is None:
            return None

        sku = item.get('data-item') or slug_sku(url)
        return enrich_candidate({
            'title': title,
            'price': price,
            'url': url,
            'sku': sku,
        }, element=item)

    def _parse_json_ld_item_list(self, soup: BeautifulSoup, seen_urls: set[str]) -> list[dict]:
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
                url = entry.get('url') or (entry.get('item') or {}).get('url')
                if not url:
                    continue
                url = absolute_url(url, BASE_URL)
                if url in seen_urls:
                    continue
                seen_urls.add(url)
                candidates.append(enrich_candidate({
                    'title': url.rsplit('/', 2)[-2].replace('-', ' ').title(),
                    'price': 0.0,
                    'url': url,
                    'sku': slug_sku(url),
                }))
                if len(candidates) >= MAX_CANDIDATES:
                    return candidates
        return candidates

    def parse_detail(self, html: str) -> dict:
        soup = BeautifulSoup(html, 'lxml')
        product = self._parse_product_json_ld(soup)

        title_el = soup.select_one('h1')
        title = title_el.get_text(' ', strip=True) if title_el else product.get('title', '')

        price = product.get('price')
        if price is None:
            price_el = soup.select_one('div.actualPrice .price') or soup.select_one('p.itemPrice')
            price = parse_price_text(price_el.get_text()) if price_el else 0.0

        sku = product.get('sku', '')
        if not sku:
            sku_el = soup.select_one('[data-sku]')
            sku = sku_el.get('data-sku', '') if sku_el else ''

        description = product.get('description', '')
        if not description:
            desc_panel = soup.select_one('.product-info-panel')
            description = desc_panel.get_text('\n', strip=True) if desc_panel else ''

        canonical = soup.select_one('link[rel="canonical"]')
        url = canonical['href'] if canonical and canonical.get('href') else ''

        availability = 'in_stock' if soup.select_one('.flag.inStock, .in-stock') else ''

        images = product.get('images', [])
        if not images:
            og_image = soup.select_one('meta[property="og:image"]')
            if og_image and og_image.get('content'):
                images = [og_image['content']]

        return {
            'title': title,
            'price': float(price or 0),
            'url': url,
            'sku': sku or None,
            'description': description,
            'availability': availability,
            'images': images,
        }

    def _parse_product_json_ld(self, soup: BeautifulSoup) -> dict:
        for script in soup.select('script[type="application/ld+json"]'):
            if not script.string:
                continue
            try:
                payload = json.loads(script.string)
            except json.JSONDecodeError:
                continue

            entries = payload if isinstance(payload, list) else [payload]
            for entry in entries:
                if not isinstance(entry, dict) or entry.get('@type') != 'Product':
                    continue
                offers = entry.get('offers') or {}
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                price = parse_price_text(str(offers.get('price', '')))
                image = entry.get('image')
                images = image if isinstance(image, list) else [image] if image else []
                return {
                    'title': entry.get('name', ''),
                    'sku': entry.get('sku', ''),
                    'description': entry.get('description', ''),
                    'price': price,
                    'images': images,
                }
        return {}
