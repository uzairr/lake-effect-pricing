import re

from bs4 import BeautifulSoup

from prices.parsers.base import BaseParser
from prices.parsers.identifiers import enrich_candidate
from prices.parsers.utils import absolute_url, parse_price_text

BASE_URL = 'https://www.sofasandsectionals.com'
MAX_CANDIDATES = 50
STARTING_AT_RE = re.compile(r'Starting\s+At\s*\$([\d,]+\.?\d*)', re.I)


class SofasAndSectionalsParser(BaseParser):
    site_name = 'sofasandsectionals.com'

    def parse_listing(self, html: str) -> list[dict]:
        soup = BeautifulSoup(html, 'lxml')
        candidates = []
        seen_urls: set[str] = set()

        for link in soup.select('a[href]'):
            if len(candidates) >= MAX_CANDIDATES:
                break

            href = link.get('href', '')
            if not href or href.startswith('#') or '/search' in href:
                continue

            h4 = link.select_one('h4')
            if not h4 and not link.select_one('div.well'):
                continue

            title = h4.get_text(' ', strip=True) if h4 else ''
            if not title:
                continue

            link_text = link.get_text(' ', strip=True)
            price_match = STARTING_AT_RE.search(link_text)
            if not price_match:
                continue

            price = parse_price_text(price_match.group(1))
            if price is None:
                continue

            url = absolute_url(href, BASE_URL)
            if url in seen_urls:
                continue
            seen_urls.add(url)

            candidates.append(enrich_candidate({
                'title': title,
                'price': price,
                'url': url,
                'sku': None,
            }, element=link))

        return candidates

    def parse_detail(self, html: str) -> dict:
        soup = BeautifulSoup(html, 'lxml')
        title_el = soup.select_one('h1')
        title = title_el.get_text(' ', strip=True) if title_el else ''

        price = None
        for node in soup.select('h1, h2, h3, h4, span, div, p'):
            text = node.get_text(' ', strip=True)
            match = STARTING_AT_RE.search(text)
            if match:
                price = parse_price_text(match.group(1))
                if price is not None:
                    break

        canonical = soup.select_one('link[rel="canonical"]')
        url = canonical['href'] if canonical and canonical.get('href') else ''

        og_image = soup.select_one('meta[property="og:image"]')
        images = [og_image['content']] if og_image and og_image.get('content') else []

        desc_el = soup.select_one('.product-description') or soup.select_one('[class*="description"]')
        description = desc_el.get_text('\n', strip=True) if desc_el else ''

        return {
            'title': title,
            'price': float(price or 0),
            'url': url,
            'sku': None,
            'description': description,
            'availability': '',
            'images': images,
        }
