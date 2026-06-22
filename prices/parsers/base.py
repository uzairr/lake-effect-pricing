from abc import ABC, abstractmethod


class BaseParser(ABC):
    site_name: str = ''

    @abstractmethod
    def parse_listing(self, html: str | dict) -> list[dict]:
        """
        Parse a search/category listing page.
        Returns lightweight candidate dicts:
        [{ 'title', 'price', 'url', 'sku', 'identifiers', ... }]
        """

    @abstractmethod
    def parse_detail(self, html: str | dict) -> dict:
        """
        Parse a full product detail page.
        Returns:
        { 'title', 'price', 'url', 'sku', 'description', 'availability', 'images' }
        """
