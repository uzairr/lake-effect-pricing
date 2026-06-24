"""Wayfair scraper via ScrapingBee."""

from prices.scrapers.wayfair.browser import fetch_wayfair_scrapingbee
from prices.scrapers.wayfair.client import WayfairFetchResult, WayfairScrapflyClient

__all__ = ['WayfairFetchResult', 'WayfairScrapflyClient', 'fetch_wayfair_scrapingbee']
