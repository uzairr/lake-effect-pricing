"""Wayfair fetch via ScrapingBee (stealth proxy + JS rendering)."""

from __future__ import annotations

import logging

from prices.scrapers.wayfair.browser_session import get_wayfair_browser_session
from prices.scrapingbee_client import FetchResult, fetch_page_result

logger = logging.getLogger(__name__)

WAYFAIR_DEFAULT_RENDERING_WAIT_MS = 8_000


def _scrapingbee_session_id(session: str) -> int:
    """Map our hex session string to ScrapingBee's integer session_id."""
    value = int(session[:8], 16) % 2_147_483_647
    return value or 1


def fetch_wayfair_scrapingbee(
    url: str,
    *,
    context: str = 'page',
    rendering_wait: int = 0,
    auto_scroll: bool = False,
    render_js: bool = True,
    use_asp: bool = True,
    session_id: str | None = None,
) -> FetchResult:
    """
    Fetch a Wayfair page through ScrapingBee.

    PerimeterX-heavy sites use stealth_proxy (~75 credits/req with JS per
    ScrapingBee docs). ``rendering_wait`` is milliseconds.
    """
    session = session_id or get_wayfair_browser_session()
    effective_wait = rendering_wait if rendering_wait > 0 else WAYFAIR_DEFAULT_RENDERING_WAIT_MS

    logger.info(
        'Wayfair ScrapingBee fetch url=%s context=%s session=%s',
        url,
        context,
        session[:8],
    )

    result = fetch_page_result(
        url,
        render_js=render_js,
        stealth_proxy=use_asp,
        premium_proxy=not use_asp,
        wait_ms=effective_wait,
        session_id=_scrapingbee_session_id(session),
        auto_scroll=auto_scroll,
        country_code='us',
    )

    logger.info(
        'Wayfair ScrapingBee done url=%s context=%s status=%s api_cost=%s content_bytes=%s',
        result.url,
        context,
        result.status_code,
        result.api_cost,
        len(result.content),
    )
    return result
