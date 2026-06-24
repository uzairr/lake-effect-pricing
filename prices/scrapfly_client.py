from __future__ import annotations

import logging
from dataclasses import dataclass

from django.conf import settings
from scrapfly import ScrapeConfig, ScrapflyClient

logger = logging.getLogger(__name__)

_client: ScrapflyClient | None = None


@dataclass(frozen=True)
class FetchResult:
    content: str
    api_cost: int | None
    status_code: int | None
    url: str


def get_client() -> ScrapflyClient:
    global _client
    if _client is None:
        if not settings.SCRAPFLY_API_KEY:
            raise ValueError('SCRAPFLY_API_KEY is not configured')
        _client = ScrapflyClient(key=settings.SCRAPFLY_API_KEY)
    return _client


def fetch_page_result(
    url: str,
    render_js: bool = False,
    use_asp: bool = False,
    rendering_wait: int | None = 0,
    auto_scroll: bool = False,
    *,
    proxy_pool: str | None = None,
    session: str | None = None,
    wait_for_selector: str | None = None,
) -> FetchResult:
    """
    Fetch a URL via Scrapfly Web Scraping API. Returns content and response metadata.
    Logs X-Scrapfly-Api-Cost when present.
    """
    config_kwargs: dict = {
        'url': url,
        'render_js': render_js,
        'asp': use_asp,
        'country': 'US',
        'retry': False,
        'auto_scroll': auto_scroll,
    }
    if rendering_wait:
        config_kwargs['rendering_wait'] = rendering_wait
    if proxy_pool:
        config_kwargs['proxy_pool'] = proxy_pool
    if session:
        config_kwargs['session'] = session
    if wait_for_selector:
        config_kwargs['wait_for_selector'] = wait_for_selector

    config = ScrapeConfig(**config_kwargs)
    result = get_client().scrape(config)
    api_cost = result.cost
    status_code = result.status_code

    logger.info(
        'Scrapfly fetch url=%s status=%s api_cost=%s content_bytes=%s',
        url,
        status_code,
        api_cost,
        len(result.content or ''),
    )

    return FetchResult(
        content=result.content or '',
        api_cost=api_cost,
        status_code=status_code,
        url=url,
    )


def fetch_page(url: str, render_js: bool = False, use_asp: bool = False) -> str:
    """Fetch a URL via Scrapfly. Returns raw HTML string."""
    return fetch_page_result(url, render_js=render_js, use_asp=use_asp).content
