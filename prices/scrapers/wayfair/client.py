from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from prices.rate_limit import (
    WAYFAIR_COOLDOWN_SECONDS_429,
    WAYFAIR_COOLDOWN_SECONDS_BLOCK,
    trigger_wayfair_cooldown,
)
from prices.scrapers.config import ScraperConfig
from prices.scrapers.exceptions import BotBlockError, ScraperError
from prices.scrapers.extraction import PageExtraction, extract_from_html
from prices.scrapers.wayfair.block_detection import is_wayfair_blocked
from prices.scrapers.wayfair.browser import fetch_wayfair_scrapingbee
from prices.scrapers.wayfair.browser_session import reset_wayfair_browser_session
from prices.scrapers.wayfair.urls import canonical_wayfair_url
from prices.scrapfly_client import FetchResult

logger = logging.getLogger(__name__)

WAYFAIR_BLOCK_ATTEMPTS = 2
WAYFAIR_BLOCK_RETRY_WAIT_SECONDS = 120


@dataclass
class WayfairFetchResult:
    content: str
    status_code: int | None = None
    url: str = ''
    api_cost: int | None = None
    extraction: PageExtraction | None = None
    attempts: int = 1


class WayfairScrapflyClient:
    """Fetch layer for Wayfair via ScrapingBee HTML API."""

    def __init__(self, config: ScraperConfig | None = None) -> None:
        self.config = config or ScraperConfig()

    def fetch(
        self,
        url: str,
        *,
        context: str = 'page',
        render_js: bool = True,
        use_asp: bool = True,
        rendering_wait: int = 0,
        auto_scroll: bool = False,
    ) -> WayfairFetchResult:
        fetch_url = canonical_wayfair_url(url)
        if fetch_url != url:
            logger.info('Wayfair canonical url %s -> %s', url, fetch_url)

        last_error: Exception | None = None

        for block_attempt in range(WAYFAIR_BLOCK_ATTEMPTS):
            if block_attempt:
                wait_seconds = WAYFAIR_BLOCK_RETRY_WAIT_SECONDS * block_attempt
                logger.warning(
                    'Wayfair %s blocked; retrying in %ss (attempt %s/%s)',
                    context,
                    wait_seconds,
                    block_attempt + 1,
                    WAYFAIR_BLOCK_ATTEMPTS,
                )
                reset_wayfair_browser_session()
                time.sleep(wait_seconds)

            try:
                result = self._fetch_with_status_retry(
                    fetch_url,
                    context=context,
                    render_js=render_js,
                    use_asp=use_asp,
                    rendering_wait=rendering_wait,
                    auto_scroll=auto_scroll,
                )
            except ScraperError as exc:
                last_error = exc
                if '429' in str(exc):
                    reset_wayfair_browser_session()
                    raise
                if block_attempt >= WAYFAIR_BLOCK_ATTEMPTS - 1:
                    raise
                reset_wayfair_browser_session()
                continue

            if is_wayfair_blocked(result.content):
                last_error = BotBlockError(f'Wayfair bot block on {context} (url={fetch_url})')
                cooldown = WAYFAIR_COOLDOWN_SECONDS_BLOCK * (block_attempt + 1)
                trigger_wayfair_cooldown(cooldown, reason=f'bot block on {context}')
                reset_wayfair_browser_session()
                logger.warning(
                    'Wayfair bot block detected url=%s context=%s attempts=%s',
                    fetch_url,
                    context,
                    result.attempts,
                )
                continue

            logger.info(
                'Wayfair fetch success url=%s context=%s status=%s attempts=%s api_cost=%s',
                fetch_url,
                context,
                result.status_code,
                result.attempts,
                result.api_cost,
            )
            return result

        assert last_error is not None
        raise last_error

    def _fetch_with_status_retry(
        self,
        url: str,
        *,
        context: str,
        render_js: bool,
        use_asp: bool,
        rendering_wait: int,
        auto_scroll: bool,
    ) -> WayfairFetchResult:
        last_result: FetchResult | None = None

        for attempt in range(self.config.max_retries):
            if attempt:
                wait_seconds = self.config.backoff_for_attempt(attempt - 1)
                logger.warning(
                    'Wayfair %s retry url=%s attempt=%s/%s wait=%ss',
                    context,
                    url,
                    attempt + 1,
                    self.config.max_retries,
                    wait_seconds,
                )
                time.sleep(wait_seconds)

            result = fetch_wayfair_scrapingbee(
                url,
                context=context,
                rendering_wait=rendering_wait,
                auto_scroll=auto_scroll,
                render_js=render_js,
                use_asp=use_asp,
            )
            last_result = result

            logger.info(
                'Wayfair ScrapingBee fetch url=%s context=%s status=%s api_cost=%s attempt=%s/%s',
                url,
                context,
                result.status_code,
                result.api_cost,
                attempt + 1,
                self.config.max_retries,
            )

            if result.status_code == 429:
                trigger_wayfair_cooldown(
                    WAYFAIR_COOLDOWN_SECONDS_429,
                    reason=f'HTTP 429 on {context}',
                )
                reset_wayfair_browser_session()
                raise ScraperError(f'HTTP 429 on {context} (url={url})')

            if result.status_code and result.status_code >= 400:
                raise ScraperError(f'HTTP {result.status_code} on {context} (url={url})')

            if not result.content:
                raise ScraperError(f'Empty {context} HTML (url={url})')

            if is_wayfair_blocked(result.content):
                last_result = result
                if attempt < self.config.max_retries - 1:
                    continue
                extraction = extract_from_html(
                    result.content,
                    url=result.url or url,
                    status_code=result.status_code or 0,
                    attempts=attempt + 1,
                )
                return WayfairFetchResult(
                    content=result.content,
                    status_code=result.status_code,
                    url=result.url or url,
                    api_cost=result.api_cost,
                    extraction=extraction,
                    attempts=attempt + 1,
                )

            extraction = extract_from_html(
                result.content,
                url=result.url or url,
                status_code=result.status_code or 0,
                attempts=attempt + 1,
            )
            return WayfairFetchResult(
                content=result.content,
                status_code=result.status_code,
                url=result.url or url,
                api_cost=result.api_cost,
                extraction=extraction,
                attempts=attempt + 1,
            )

        assert last_result is not None
        raise ScraperError(f'Failed to fetch {context} (url={url})')
