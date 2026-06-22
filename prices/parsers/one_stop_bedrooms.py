import re

from bs4 import BeautifulSoup

from prices.parsers.base import BaseParser
from prices.parsers.identifiers import enrich_candidate
from prices.parsers.utils import absolute_url, parse_price_text

BASE_URL = 'https://www.1stopbedrooms.com'
MAX_CANDIDATES = 50
PRODUCT_TILE_RE = re.compile(
    r'Web ID:\s*(?P<sku>qb\d+)\s+(?P<title>.+?)\s+\d+\s+\$(?P<price>[\d,]+\.\d{2})'
)


class OneStopBedroomsParser(BaseParser):
    site_name = '1stopbedrooms.com'

    def parse_listing(self, html: str | dict) -> list[dict]:
        if isinstance(html, dict):
            return []
        soup = BeautifulSoup(html, 'lxml')
        candidates = []
        seen_urls: set[str] = set()

        for tile in soup.select('div[data-id="search__product"]'):
            if len(candidates) >= MAX_CANDIDATES:
                break

            link = tile.select_one('a[href]')
            if not link or not link.get('href'):
                continue

            url = absolute_url(link['href'], BASE_URL)
            if url in seen_urls:
                continue
            seen_urls.add(url)

            text = tile.get_text(' ', strip=True)
            match = PRODUCT_TILE_RE.search(text)
            sku = tile.get('data-ext-sku') or (match.group('sku') if match else None)
            title = match.group('title').strip() if match else link.get_text(' ', strip=True)
            price = parse_price_text(match.group('price')) if match else parse_price_text(text)
            if not title or price is None:
                continue

            candidates.append(enrich_candidate({
                'title': title,
                'price': price,
                'url': url,
                'sku': sku,
                'web_id': sku,
            }, element=tile))

        return candidates

    def parse_detail(self, html: str | dict) -> dict:
        if isinstance(html, dict):
            return {
                'title': '',
                'price': 0.0,
                'url': '',
                'sku': None,
                'description': '',
                'availability': '',
                'images': [],
            }
        soup = BeautifulSoup(html, 'lxml')
        title_el = soup.select_one('h1')
        title = title_el.get_text(' ', strip=True) if title_el else ''

        price_el = soup.select_one('[class*="price"], [data-testid*="price"]')
        price = parse_price_text(price_el.get_text()) if price_el else 0.0

        sku_el = soup.select_one('[data-ext-sku]')
        sku = sku_el.get('data-ext-sku') if sku_el else None

        canonical = soup.select_one('link[rel="canonical"]')
        url = canonical['href'] if canonical and canonical.get('href') else ''

        og_image = soup.select_one('meta[property="og:image"]')
        images = [og_image['content']] if og_image and og_image.get('content') else []

        return {
            'title': title,
            'price': float(price or 0),
            'url': url,
            'sku': sku,
            'description': '',
            'availability': '',
            'images': images,
        }
