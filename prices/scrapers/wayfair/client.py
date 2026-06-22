from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from prices.scrapers.config import ScraperConfig
from prices.scrapers.exceptions import BotBlockError, ScraperError
from prices.scrapers.extraction import PageExtraction, extract_from_html
from prices.scrapers.wayfair.parser import is_wayfair_blocked
from prices.scrapfly_client import FetchResult, fetch_page_result

logger = logging.getLogger(__name__)

WAYFAIR_BLOCK_ATTEMPTS = 3
WAYFAIR_BLOCK_RETRY_WAIT_SECONDS = 60


@dataclass
class WayfairFetchResult:
    content: str
    status_code: int | None = None
    url: str = ''
    api_cost: int | None = None
    extraction: PageExtraction | None = None
    attempts: int = 1


class WayfairScrapflyClient:
    """Fetch layer for Wayfair via Scrapfly with block detection and retries."""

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
                time.sleep(wait_seconds)

            try:
                result = self._fetch_with_status_retry(
                    url,
                    context=context,
                    render_js=render_js,
                    use_asp=use_asp,
                    rendering_wait=rendering_wait,
                    auto_scroll=auto_scroll,
                )
            except ScraperError as exc:
                last_error = exc
                if block_attempt >= WAYFAIR_BLOCK_ATTEMPTS - 1:
                    raise
                continue

            if is_wayfair_blocked(result.content):
                last_error = BotBlockError(f'Wayfair bot block on {context} (url={url})')
                logger.warning(
                    'Wayfair bot block detected url=%s context=%s attempts=%s',
                    url,
                    context,
                    result.attempts,
                )
                continue

            logger.info(
                'Wayfair fetch success url=%s context=%s status=%s attempts=%s api_cost=%s',
                url,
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

            result = fetch_page_result(
                url,
                render_js=render_js,
                use_asp=use_asp,
                rendering_wait=rendering_wait,
                auto_scroll=auto_scroll,
            )
            last_result = result

            logger.info(
                'Scrapfly fetch url=%s context=%s status=%s api_cost=%s attempt=%s/%s',
                url,
                context,
                result.status_code,
                result.api_cost,
                attempt + 1,
                self.config.max_retries,
            )

            if result.status_code == 429:
                if attempt >= self.config.max_retries - 1:
                    raise ScraperError(f'HTTP 429 on {context} after {self.config.max_retries} attempts')
                continue

            if result.status_code and result.status_code >= 400:
                raise ScraperError(f'HTTP {result.status_code} on {context} (url={url})')

            if not result.content:
                raise ScraperError(f'Empty {context} HTML (url={url})')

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
