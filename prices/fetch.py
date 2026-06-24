from __future__ import annotations

from dataclasses import dataclass

from catalog.models import ClientProduct
from competitors.models import CompetitorSite
from prices.query_builder import build_query
from prices.rate_limit import throttle_host
from prices.scrape_options import SITE_SCRAPE_OPTIONS
from prices.scrapers.config import ScraperConfig
from prices.scrapers.exceptions import ScraperError
from prices.scrapers.extraction import PageExtraction
from prices.scrapers.wayfair.client import WayfairFetchResult, WayfairScrapflyClient
from prices.scrapfly_client import fetch_page_result
from prices.serpapi_client import extract_asin, get_amazon_product, search_amazon

ListingPayload = str | dict | PageExtraction

WAYFAIR_BLOCK_ATTEMPTS = 3
WAYFAIR_BLOCK_RETRY_WAIT_SECONDS = 60
WAYFAIR_DETAIL_DELAY_SECONDS = 60

_wayfair_client: WayfairScrapflyClient | None = None


@dataclass
class ListingFetchResult:
    payload: ListingPayload
    api_cost: int | None
    search_url: str
    source: str


@dataclass
class DetailFetchResult:
    payload: ListingPayload
    api_cost: int | None


def _get_wayfair_client() -> WayfairScrapflyClient:
    global _wayfair_client
    if _wayfair_client is None:
        _wayfair_client = WayfairScrapflyClient(ScraperConfig())
    return _wayfair_client


def _raise_if_bad(result, context: str) -> None:
    if not result.content:
        raise RuntimeError(
            f'Empty {context} HTML (status={getattr(result, "status_code", None)}, '
            f'api_cost={getattr(result, "api_cost", None)})'
        )
    status = getattr(result, 'status_code', None)
    if status and status >= 400:
        raise RuntimeError(f'HTTP {status} on {context} (api_cost={getattr(result, "api_cost", None)})')


def _wayfair_rate_limit_key(context: str) -> str:
    return 'wayfair.com:detail' if context == 'detail' else 'wayfair.com'


def _wayfair_scrape_options() -> dict:
    return SITE_SCRAPE_OPTIONS.get('wayfair.com', {})


def _fetch_wayfair(url: str, context: str, site: CompetitorSite) -> WayfairFetchResult:
    """Fetch Wayfair via Scrapfly with throttling and bot-block retries."""
    throttle_host(_wayfair_rate_limit_key(context))
    options = _wayfair_scrape_options()
    client = _get_wayfair_client()

    try:
        result = client.fetch(
            url,
            context=context,
            render_js=site.render_js,
            use_asp=site.use_asp,
            **options,
        )
        _raise_if_bad(result, context)
        return result
    except ScraperError as exc:
        raise RuntimeError(str(exc)) from exc


def fetch_listing(site: CompetitorSite, product: ClientProduct) -> ListingFetchResult:
    query = build_query(product)

    if site.scrape_provider == 'serpapi':
        result = search_amazon(query)
        return ListingFetchResult(
            payload=result.payload,
            api_cost=None,
            search_url=f'serpapi:amazon?q={query}',
            source='serpapi',
        )

    search_url = site.build_search_url(query)

    if site.scrape_provider == 'requests':
        from prices.direct_client import fetch_page_direct

        result = fetch_page_direct(search_url)
        _raise_if_bad(result, 'listing')
        return ListingFetchResult(
            payload=result.content,
            api_cost=None,
            search_url=search_url,
            source='requests',
        )

    if site.name == 'wayfair.com':
        result = _fetch_wayfair(search_url, 'listing', site)
        payload = result.extraction if result.extraction is not None else result.content
        return ListingFetchResult(
            payload=payload,
            api_cost=result.api_cost,
            search_url=search_url,
            source='scrapingbee',
        )

    scrape_options = SITE_SCRAPE_OPTIONS.get(site.name, {})
    result = fetch_page_result(
        search_url,
        render_js=site.render_js,
        use_asp=site.use_asp,
        **scrape_options,
    )
    _raise_if_bad(result, 'listing')
    return ListingFetchResult(
        payload=result.content,
        api_cost=result.api_cost,
        search_url=search_url,
        source='scrapfly',
    )


def fetch_detail(site: CompetitorSite, match: dict) -> DetailFetchResult:
    if site.scrape_provider == 'serpapi':
        asin = match.get('sku') or extract_asin(match.get('url', ''))
        if not asin:
            raise ValueError(f'Cannot resolve Amazon ASIN from match: {match}')
        result = get_amazon_product(asin)
        return DetailFetchResult(payload=result.payload, api_cost=None)

    url = match['url']

    if site.scrape_provider == 'requests':
        from prices.direct_client import fetch_page_direct

        result = fetch_page_direct(url)
        _raise_if_bad(result, 'detail')
        return DetailFetchResult(payload=result.content, api_cost=None)

    if site.name == 'wayfair.com':
        result = _fetch_wayfair(url, 'detail', site)
        payload = result.extraction if result.extraction is not None else result.content
        return DetailFetchResult(payload=payload, api_cost=result.api_cost)

    scrape_options = SITE_SCRAPE_OPTIONS.get(site.name, {})
    result = fetch_page_result(
        url,
        render_js=site.render_js,
        use_asp=site.use_asp,
        **scrape_options,
    )
    _raise_if_bad(result, 'detail')
    return DetailFetchResult(payload=result.content, api_cost=result.api_cost)
