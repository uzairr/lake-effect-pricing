from __future__ import annotations

import logging
from dataclasses import dataclass

from django.conf import settings
from scrapingbee import ScrapingBeeClient

logger = logging.getLogger(__name__)

_client: ScrapingBeeClient | None = None


@dataclass(frozen=True)
class FetchResult:
    content: str
    api_cost: int | None
    status_code: int | None
    url: str


def get_client() -> ScrapingBeeClient:
    global _client
    if _client is None:
        if not settings.SCRAPINGBEE_API_KEY:
            raise ValueError('SCRAPINGBEE_API_KEY is not configured')
        _client = ScrapingBeeClient(api_key=settings.SCRAPINGBEE_API_KEY)
    return _client


def _parse_api_cost(response) -> int | None:
    raw = response.headers.get('Spb-cost')
    if raw is None:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def fetch_page_result(
    url: str,
    *,
    render_js: bool = True,
    stealth_proxy: bool = False,
    premium_proxy: bool = False,
    country_code: str = 'us',
    wait_ms: int = 0,
    session_id: int | None = None,
    auto_scroll: bool = False,
) -> FetchResult:
    """
    Fetch a URL via ScrapingBee HTML API.

    See https://www.scrapingbee.com/documentation/
    """
    params: dict[str, str | int | bool] = {
        'render_js': render_js,
        'country_code': country_code,
        'transparent_status_code': True,
    }

    if stealth_proxy:
        params['stealth_proxy'] = True
    elif premium_proxy:
        params['premium_proxy'] = True

    if wait_ms > 0:
        params['wait'] = wait_ms

    if session_id is not None:
        params['session_id'] = session_id

    # infinite_scroll is not supported with stealth_proxy (ScrapingBee docs).
    if auto_scroll and not stealth_proxy:
        params['js_scenario'] = {'instructions': [{'infinite_scroll': {'max_count': 5, 'delay': 250}}]}

    response = get_client().get(url, params=params)
    api_cost = _parse_api_cost(response)
    status_code = response.status_code

    logger.info(
        'ScrapingBee fetch url=%s status=%s api_cost=%s content_bytes=%s',
        url,
        status_code,
        api_cost,
        len(response.text or ''),
    )

    return FetchResult(
        content=response.text or '',
        api_cost=api_cost,
        status_code=status_code,
        url=url,
    )
