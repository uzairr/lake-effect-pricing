from bs4 import BeautifulSoup

from prices.parsers.base import BaseParser
from prices.parsers.identifiers import enrich_candidate
from prices.parsers.utils import absolute_url, parse_price_text

BASE_URL = 'https://www.homemakers.com'
MAX_CANDIDATES = 50


class HomemakersParser(BaseParser):
    site_name = 'homemakers.com'

    def parse_listing(self, html: str) -> list[dict]:
        soup = BeautifulSoup(html, 'lxml')
        candidates = []
        seen_urls: set[str] = set()

        tiles = soup.select('div.b-product_tile')
        if not tiles:
            tiles = soup.select('[data-pid]')

        for tile in tiles:
            if len(candidates) >= MAX_CANDIDATES:
                break

            link = tile.select_one('a.b-product_tile-link') or tile.select_one('a[href]')
            if not link or not link.get('href'):
                continue

            title_el = (
                tile.select_one('.b-product_tile-title')
                or tile.select_one('.b-product_tile-name')
                or link
            )
            title = title_el.get_text(' ', strip=True)
            if not title:
                continue

            price_el = (
                tile.select_one('.b-product_tile-price')
                or tile.select_one('.b-price')
                or tile.select_one('[class*="price"]')
            )
            price = parse_price_text(price_el.get_text()) if price_el else None
            if price is None:
                continue

            url = absolute_url(link['href'], BASE_URL)
            if url in seen_urls:
                continue
            seen_urls.add(url)

            sku = tile.get('data-pid') or None
            candidates.append(enrich_candidate({
                'title': title,
                'price': price,
                'url': url,
                'sku': sku,
            }, element=tile))

        return candidates

    def parse_detail(self, html: str) -> dict:
        soup = BeautifulSoup(html, 'lxml')
        title_el = soup.select_one('h1.b-product_name') or soup.select_one('h1')
        title = title_el.get_text(' ', strip=True) if title_el else ''

        price_el = (
            soup.select_one('.b-product_price')
            or soup.select_one('.sales .value')
            or soup.select_one('[class*="price"]')
        )
        price = parse_price_text(price_el.get_text()) if price_el else 0.0

        sku_el = soup.select_one('[data-pid]')
        sku = sku_el.get('data-pid') if sku_el else None

        canonical = soup.select_one('link[rel="canonical"]')
        url = canonical['href'] if canonical and canonical.get('href') else ''

        desc_el = soup.select_one('.b-product_long_description') or soup.select_one('.description')
        description = desc_el.get_text('\n', strip=True) if desc_el else ''

        og_image = soup.select_one('meta[property="og:image"]')
        images = [og_image['content']] if og_image and og_image.get('content') else []

        availability = ''
        avail_el = soup.select_one('.b-product_availability, .availability')
        if avail_el:
            availability = avail_el.get_text(' ', strip=True)

        return {
            'title': title,
            'price': float(price or 0),
            'url': url,
            'sku': sku,
            'description': description,
            'availability': availability,
            'images': images,
        }
