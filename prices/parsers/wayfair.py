from prices.parsers.generic_html import ConfiguredHtmlParser
from prices.scrapers.extraction import PageExtraction
from prices.scrapers.wayfair.block_detection import is_wayfair_blocked
from prices.scrapers.wayfair.parser import WayfairHtmlParser

_parser = WayfairHtmlParser()


class WayfairParser(ConfiguredHtmlParser):
    """Wayfair parser delegating to the scraper parsing layer."""

    site_name = 'wayfair.com'
    base_url = 'https://www.wayfair.com'
    extra_tile_selectors = WayfairHtmlParser.extra_tile_selectors

    def parse_listing(self, html: str | dict | PageExtraction) -> list[dict]:
        return _parser.parse_listing(html)

    def parse_detail(self, html: str | dict | PageExtraction) -> dict:
        detail = _parser.parse_detail(html)
        return {
            'title': detail.get('title', ''),
            'price': detail.get('price', 0.0),
            'url': detail.get('url', ''),
            'sku': detail.get('sku'),
            'description': detail.get('description', ''),
            'availability': detail.get('availability', ''),
            'images': detail.get('images', []),
        }


__all__ = ['WayfairParser', 'is_wayfair_blocked']
