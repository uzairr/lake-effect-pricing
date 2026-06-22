from __future__ import annotations

import json
import logging
import re
from urllib.parse import urlparse, urlunparse

from bs4 import BeautifulSoup

from prices.parsers.identifiers import enrich_candidate
from prices.parsers.utils import absolute_url, parse_price_text
from prices.scrapers.extraction import PageExtraction

logger = logging.getLogger(__name__)

MAX_CANDIDATES = 50
SKIP_LINK_TITLES = frozenset({
    'sale',
    'open box',
    'clearance',
    'add to cart',
    'shop now',
    'see price in cart',
})
PRICE_IN_TEXT_RE = re.compile(r'\$[\d,]+\.?\d*')
WAYFAIR_BLOCK_MARKERS = (
    'px-captcha',
    'access to this page has been denied',
)
MIN_WAYFAIR_LISTING_BYTES = 200_000
WAYFAIR_BASE_URL = 'https://www.wayfair.com'


class WayfairHtmlParser:
    """Parsing layer: extract product data from rendered HTML or captured API JSON."""

    base_url = WAYFAIR_BASE_URL
    extra_tile_selectors = ['div.ProductCard', '[data-enzyme-id="productBoxContainer"]']

    def parse_extraction(self, extraction: PageExtraction) -> list[dict]:
        api_candidates = self._parse_listing_from_api(extraction.api_payloads)
        if api_candidates:
            logger.info(
                'Listing parse success source=api count=%s url=%s',
                len(api_candidates),
                extraction.url,
            )
            return api_candidates[:MAX_CANDIDATES]

        candidates = self.parse_listing_html(extraction.html)
        if candidates:
            logger.info(
                'Listing parse success source=html count=%s url=%s',
                len(candidates),
                extraction.url,
            )
        else:
            logger.warning('Listing parse failure url=%s', extraction.url)
        return candidates

    def parse_listing(self, html: str | dict | PageExtraction) -> list[dict]:
        if isinstance(html, PageExtraction):
            return self.parse_extraction(html)
        if isinstance(html, dict):
            api_candidates = self._parse_listing_from_api([html])
            return api_candidates[:MAX_CANDIDATES]
        return self.parse_listing_html(html)

    def parse_listing_html(self, html: str) -> list[dict]:
        candidates = self._parse_pdp_links(html)
        if candidates:
            return candidates[:MAX_CANDIDATES]
        return self._parse_generic_tiles(html)

    def parse_detail(self, html: str | dict | PageExtraction) -> dict:
        if isinstance(html, PageExtraction):
            return self.parse_detail_extraction(html)
        if isinstance(html, dict):
            detail = self._parse_detail_from_api(html)
            if detail:
                return detail
        return self.parse_detail_html(html if isinstance(html, str) else '')

    def parse_detail_extraction(self, extraction: PageExtraction) -> dict:
        for payload in extraction.api_payloads:
            detail = self._parse_detail_from_api(payload)
            if detail and detail.get('title'):
                logger.info('Detail parse success source=api url=%s', extraction.url)
                return detail

        detail = self.parse_detail_html(extraction.html)
        if detail.get('title'):
            logger.info('Detail parse success source=html url=%s', extraction.url)
        else:
            logger.warning('Detail parse failure url=%s', extraction.url)
        return detail

    def _parse_listing_from_api(self, payloads: list) -> list[dict]:
        candidates: list[dict] = []
        seen_urls: set[str] = set()

        for payload in payloads:
            for item in self._walk_product_nodes(payload):
                candidate = self._product_node_to_candidate(item)
                if not candidate:
                    continue
                url = candidate['url']
                if url in seen_urls:
                    continue
                seen_urls.add(url)
                candidates.append(enrich_candidate(candidate))
                if len(candidates) >= MAX_CANDIDATES:
                    return candidates
        return candidates

    def _walk_product_nodes(self, node, *, _depth: int = 0) -> list[dict]:
        if _depth > 12:
            return []
        if isinstance(node, dict):
            if self._looks_like_product(node):
                return [node]
            found: list[dict] = []
            for value in node.values():
                found.extend(self._walk_product_nodes(value, _depth=_depth + 1))
            return found
        if isinstance(node, list):
            found = []
            for entry in node:
                found.extend(self._walk_product_nodes(entry, _depth=_depth + 1))
            return found
        return []

    def _looks_like_product(self, node: dict) -> bool:
        has_url = any(
            isinstance(node.get(key), str) and '/pdp/' in node[key].lower()
            for key in ('url', 'productUrl', 'pdpUrl', 'canonicalUrl', 'listingUrl')
        )
        has_name = any(isinstance(node.get(key), str) and node[key] for key in ('name', 'title', 'productName'))
        has_price = self._extract_price(node) is not None
        return has_url and has_name and has_price

    def _product_node_to_candidate(self, node: dict) -> dict | None:
        url = (
            node.get('url')
            or node.get('productUrl')
            or node.get('pdpUrl')
            or node.get('canonicalUrl')
            or node.get('listingUrl')
        )
        title = node.get('name') or node.get('title') or node.get('productName')
        price = self._extract_price(node)
        if not url or not title or price is None:
            return None
        return {
            'title': str(title).strip(),
            'price': price,
            'url': absolute_url(str(url), self.base_url),
            'sku': node.get('sku') or node.get('manufacturerPartNumber') or node.get('partNumber'),
        }

    def _extract_price(self, node: dict) -> float | None:
        for key in ('price', 'salePrice', 'listPrice', 'currentPrice', 'displayPrice'):
            if key in node:
                parsed = parse_price_text(str(node[key]))
                if parsed is not None:
                    return parsed
        offers = node.get('offers')
        if isinstance(offers, dict):
            return parse_price_text(str(offers.get('price', '')))
        if isinstance(offers, list) and offers:
            return parse_price_text(str(offers[0].get('price', '')))
        pricing = node.get('pricing')
        if isinstance(pricing, dict):
            for key in ('price', 'salePrice', 'customerPrice'):
                parsed = parse_price_text(str(pricing.get(key, '')))
                if parsed is not None:
                    return parsed
        return None

    def _parse_pdp_links(self, html: str) -> list[dict]:
        soup = BeautifulSoup(html, 'lxml')
        grouped: dict[str, dict] = {}

        for link in soup.select('a[href*="/pdp/"]'):
            href = link.get('href', '')
            if not href or href.startswith('#'):
                continue

            title = link.get_text(' ', strip=True)
            if len(title) < 8 or title.lower() in SKIP_LINK_TITLES:
                continue

            canonical_url = self._canonical_pdp_url(href)
            existing = grouped.get(canonical_url)
            if existing is None or len(title) > len(existing['title']):
                grouped[canonical_url] = {
                    'title': title,
                    'url': absolute_url(href, self.base_url),
                    'element': link,
                }

        candidates: list[dict] = []
        for entry in grouped.values():
            price = self._price_from_ancestors(entry['element'])
            if price is None:
                continue
            candidates.append(enrich_candidate({
                'title': entry['title'],
                'price': price,
                'url': entry['url'],
                'sku': None,
            }, element=entry['element']))
        return candidates

    def _parse_generic_tiles(self, html: str) -> list[dict]:
        soup = BeautifulSoup(html, 'lxml')
        candidates: list[dict] = []
        seen_urls: set[str] = set()

        for selector in self.extra_tile_selectors:
            for tile in soup.select(selector):
                link = tile.select_one('a[href]')
                if not link or not link.get('href'):
                    continue
                href = link['href']
                if href.startswith('#'):
                    continue
                title = link.get_text(' ', strip=True)
                if len(title) < 8:
                    continue
                price = parse_price_text(tile.get_text(' ', strip=True))
                if price is None:
                    continue
                url = absolute_url(href, self.base_url)
                if url in seen_urls:
                    continue
                seen_urls.add(url)
                candidates.append(enrich_candidate({
                    'title': title,
                    'price': price,
                    'url': url,
                    'sku': None,
                }, element=tile))
                if len(candidates) >= MAX_CANDIDATES:
                    return candidates
        return candidates

    def parse_detail_html(self, html: str) -> dict:
        soup = BeautifulSoup(html, 'lxml')

        json_ld_detail = self._parse_detail_json_ld(soup)
        if json_ld_detail:
            return json_ld_detail

        title_el = soup.select_one('h1')
        title = title_el.get_text(' ', strip=True) if title_el else ''

        price_el = soup.select_one(
            '[data-enzyme-id="PriceDisplay"], [class*="price"], [itemprop="price"]'
        )
        price = parse_price_text(price_el.get_text()) if price_el else 0.0

        sku_el = soup.select_one('[data-sku], [data-pid], [data-product-id]')
        sku = None
        if sku_el:
            sku = sku_el.get('data-sku') or sku_el.get('data-pid') or sku_el.get('data-product-id')

        canonical = soup.select_one('link[rel="canonical"]')
        url = canonical['href'] if canonical and canonical.get('href') else ''

        desc_el = soup.select_one(
            '[data-enzyme-id="ProductOverview"], [class*="description"], .product-description'
        )
        description = desc_el.get_text('\n', strip=True) if desc_el else ''

        images = self._extract_images(soup)
        dimensions = self._extract_dimensions(soup)
        categories = self._extract_category_hierarchy(soup)
        rating, review_count = self._extract_ratings(soup)

        return {
            'title': title,
            'price': float(price or 0),
            'url': url,
            'sku': sku,
            'description': description,
            'availability': '',
            'images': images,
            'dimensions': dimensions,
            'categories': categories,
            'rating': rating,
            'review_count': review_count,
        }

    def _parse_detail_from_api(self, payload: dict | list) -> dict | None:
        for node in self._walk_product_nodes(payload):
            title = node.get('name') or node.get('title') or node.get('productName')
            price = self._extract_price(node)
            url = (
                node.get('url')
                or node.get('productUrl')
                or node.get('pdpUrl')
                or node.get('canonicalUrl')
            )
            if not title or price is None:
                continue
            images = node.get('images') or node.get('imageUrls') or []
            if isinstance(images, str):
                images = [images]
            elif isinstance(images, dict):
                images = list(images.values())

            rating_block = node.get('rating') or node.get('reviews') or {}
            rating = None
            review_count = None
            if isinstance(rating_block, dict):
                rating = rating_block.get('average') or rating_block.get('score')
                review_count = rating_block.get('count') or rating_block.get('reviewCount')
            elif isinstance(rating_block, (int, float)):
                rating = float(rating_block)

            return {
                'title': str(title).strip(),
                'price': float(price),
                'url': absolute_url(str(url), self.base_url) if url else '',
                'sku': node.get('sku') or node.get('manufacturerPartNumber'),
                'description': node.get('description') or node.get('productDescription') or '',
                'availability': node.get('availability') or '',
                'images': [str(img) for img in images if img],
                'dimensions': node.get('dimensions') or {},
                'categories': node.get('categories') or node.get('breadcrumbs') or [],
                'rating': rating,
                'review_count': review_count,
            }
        return None

    def _parse_detail_json_ld(self, soup: BeautifulSoup) -> dict | None:
        for script in soup.select('script[type="application/ld+json"]'):
            if not script.string:
                continue
            try:
                payload = json.loads(script.string)
            except json.JSONDecodeError:
                continue
            nodes = payload if isinstance(payload, list) else [payload]
            for node in nodes:
                if not isinstance(node, dict) or node.get('@type') != 'Product':
                    continue
                offers = node.get('offers') or {}
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                price = parse_price_text(str(offers.get('price', '')))
                aggregate = node.get('aggregateRating') or {}
                images = node.get('image') or []
                if isinstance(images, str):
                    images = [images]
                return {
                    'title': node.get('name', ''),
                    'price': float(price or 0),
                    'url': node.get('url', ''),
                    'sku': node.get('sku') or node.get('mpn'),
                    'description': node.get('description', ''),
                    'availability': offers.get('availability', ''),
                    'images': images,
                    'dimensions': {},
                    'categories': [],
                    'rating': aggregate.get('ratingValue'),
                    'review_count': aggregate.get('reviewCount'),
                }
        return None

    def _extract_images(self, soup: BeautifulSoup) -> list[str]:
        images: list[str] = []
        og_image = soup.select_one('meta[property="og:image"]')
        if og_image and og_image.get('content'):
            images.append(og_image['content'])
        for img in soup.select('[data-enzyme-id="ProductImage"] img, .ProductDetailImage img'):
            src = img.get('src') or img.get('data-src')
            if src and src not in images:
                images.append(src)
        return images

    def _extract_dimensions(self, soup: BeautifulSoup) -> dict:
        dimensions: dict[str, str] = {}
        for row in soup.select('[data-enzyme-id="ProductDimensions"] tr, .ProductDimensions tr'):
            cells = row.select('th, td')
            if len(cells) >= 2:
                key = cells[0].get_text(' ', strip=True)
                value = cells[1].get_text(' ', strip=True)
                if key and value:
                    dimensions[key] = value
        return dimensions

    def _extract_category_hierarchy(self, soup: BeautifulSoup) -> list[str]:
        crumbs: list[str] = []
        for link in soup.select('[data-enzyme-id="Breadcrumbs"] a, nav[aria-label="breadcrumb"] a'):
            text = link.get_text(' ', strip=True)
            if text:
                crumbs.append(text)
        return crumbs

    def _extract_ratings(self, soup: BeautifulSoup) -> tuple[float | None, int | None]:
        rating_el = soup.select_one('[data-enzyme-id="ReviewsRating"], [itemprop="ratingValue"]')
        count_el = soup.select_one('[data-enzyme-id="ReviewsCount"], [itemprop="reviewCount"]')
        rating = parse_price_text(rating_el.get_text()) if rating_el else None
        review_count = None
        if count_el:
            match = re.search(r'(\d+)', count_el.get_text(' ', strip=True).replace(',', ''))
            if match:
                review_count = int(match.group(1))
        return rating, review_count

    def _canonical_pdp_url(self, href: str) -> str:
        full = absolute_url(href, self.base_url)
        parsed = urlparse(full)
        return urlunparse((parsed.scheme, parsed.netloc, parsed.path, '', '', ''))

    def _price_from_ancestors(self, node, max_levels: int = 10) -> float | None:
        current = node.parent
        for _ in range(max_levels):
            if current is None:
                break
            for price_match in PRICE_IN_TEXT_RE.findall(current.get_text(' ', strip=True)):
                price = parse_price_text(price_match)
                if price is not None:
                    return price
            current = current.parent
        return None


def is_wayfair_blocked(html: str) -> bool:
    """Detect PerimeterX / rate-limit pages that return without product listings."""
    lowered = html.lower()
    if any(marker in lowered for marker in WAYFAIR_BLOCK_MARKERS):
        return True
    if '/pdp/' not in lowered and len(html) < MIN_WAYFAIR_LISTING_BYTES:
        return True
    return False
