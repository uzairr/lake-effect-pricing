"""Plain requests-based HTTP fetcher for sites that need no external scrape API."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import random

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT = (10, 30)
MAX_RETRIES = 5
RETRY_BACKOFF_SECONDS = 8

WAYFAIR_BASE_URL = 'https://www.wayfair.com'
WAYFAIR_MAX_RETRIES = 6
WAYFAIR_RETRY_BASE_SECONDS = 15
WAYFAIR_MIN_RETRY_SECONDS = 15
WAYFAIR_MAX_RETRY_SECONDS = 120

CHROME_USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/124.0.0.0 Safari/537.36'
)

DEFAULT_HEADERS = {
    'User-Agent': CHROME_USER_AGENT,
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.9',
    'Accept-Encoding': 'gzip, deflate, br',
    'Cache-Control': 'no-cache',
    'Pragma': 'no-cache',
    'Sec-Fetch-Dest': 'document',
    'Sec-Fetch-Mode': 'navigate',
    'Sec-Fetch-Site': 'none',
    'Sec-Fetch-User': '?1',
    'Upgrade-Insecure-Requests': '1',
}

_session: requests.Session | None = None


@dataclass(frozen=True)
class DirectFetchResult:
    content: str
    api_cost: None = None
    status_code: int | None = None
    url: str = ''


def is_wayfair_url(url: str) -> bool:
    return 'wayfair.com' in url.lower()


def build_wayfair_headers(url: str) -> dict[str, str]:
    """Build browser-like headers for Wayfair with context-appropriate navigation hints."""
    lowered = url.lower()
    is_search = 'keyword.php' in lowered
    is_pdp = '/pdp/' in lowered

    if is_pdp:
        referer = f'{WAYFAIR_BASE_URL}/keyword.php?keyword='
        sec_fetch_site = 'same-origin'
    elif is_search:
        referer = f'{WAYFAIR_BASE_URL}/'
        sec_fetch_site = 'same-origin'
    else:
        referer = f'{WAYFAIR_BASE_URL}/'
        sec_fetch_site = 'none'

    return {
        'User-Agent': CHROME_USER_AGENT,
        'Accept': DEFAULT_HEADERS['Accept'],
        'Accept-Language': DEFAULT_HEADERS['Accept-Language'],
        'Accept-Encoding': DEFAULT_HEADERS['Accept-Encoding'],
        'Cache-Control': 'no-cache',
        'Pragma': 'no-cache',
        'Connection': 'keep-alive',
        'DNT': '1',
        'Upgrade-Insecure-Requests': '1',
        'sec-ch-ua': '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"Windows"',
        'Sec-Fetch-Dest': 'document',
        'Sec-Fetch-Mode': 'navigate',
        'Sec-Fetch-Site': sec_fetch_site,
        'Sec-Fetch-User': '?1',
        'Referer': referer,
    }


def parse_retry_after(response: requests.Response) -> int | None:
    raw = response.headers.get('Retry-After')
    if not raw:
        return None
    try:
        return max(int(raw.strip()), 1)
    except ValueError:
        return None


def retry_wait_seconds(
    response: requests.Response,
    attempt: int,
    *,
    base_seconds: int,
    min_seconds: int,
    max_seconds: int,
) -> int:
    retry_after = parse_retry_after(response)
    if retry_after is not None:
        return min(max(retry_after, min_seconds), max_seconds)
    wait = base_seconds * (2 ** attempt)
    wait = min(max(wait, min_seconds), max_seconds)
    return wait + random.uniform(0, wait * 0.25)


def get_session() -> requests.Session:
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers.update(DEFAULT_HEADERS)
    return _session


def reset_session() -> None:
    """Drop cookies/state so the next fetch starts clean."""
    global _session
    if _session is not None:
        _session.close()
    _session = None


def _log_fetch(url: str, response: requests.Response, attempt: int) -> None:
    logger.info(
        'Direct fetch url=%s status=%s content_bytes=%s attempt=%s',
        url,
        response.status_code,
        len(response.content),
        attempt + 1,
    )


def _new_wayfair_session(headers: dict[str, str]) -> requests.Session:
    """Ephemeral session with urllib3 retry for 429/503 and Retry-After support."""
    session = requests.Session()
    session.headers.update(headers)
    retry = Retry(
        total=5,
        backoff_factor=2,
        status_forcelist=[429, 503],
        allowed_methods=['GET', 'HEAD'],
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount('https://', adapter)
    session.mount('http://', adapter)
    return session


def _fetch_wayfair(url: str) -> DirectFetchResult:
    """Fetch Wayfair with a fresh session, browser headers, and urllib3 429 retries."""
    headers = build_wayfair_headers(url)
    session = _new_wayfair_session(headers)
    try:
        response = session.get(url, timeout=REQUEST_TIMEOUT)
        _log_fetch(url, response, 0)
        return DirectFetchResult(
            content=response.text,
            status_code=response.status_code,
            url=str(response.url),
        )
    finally:
        session.close()


def _fetch_with_shared_session(url: str) -> DirectFetchResult:
    """Fetch non-Wayfair URLs using a shared session; reset on 429."""
    last_response: requests.Response | None = None

    for attempt in range(MAX_RETRIES):
        if attempt:
            reset_session()
        session = get_session()
        response = session.get(url, timeout=REQUEST_TIMEOUT)
        last_response = response
        _log_fetch(url, response, attempt)

        if response.status_code != 429:
            break

        if attempt < MAX_RETRIES - 1:
            wait_seconds = retry_wait_seconds(
                response,
                attempt,
                base_seconds=RETRY_BACKOFF_SECONDS,
                min_seconds=RETRY_BACKOFF_SECONDS,
                max_seconds=RETRY_BACKOFF_SECONDS * MAX_RETRIES,
            )
            logger.warning(
                'Direct fetch rate limited (429) for %s; resetting session, retry in %ss',
                url,
                wait_seconds,
            )
            time.sleep(wait_seconds)

    assert last_response is not None
    return DirectFetchResult(
        content=last_response.text,
        status_code=last_response.status_code,
        url=str(last_response.url),
    )


def fetch_page_direct(url: str) -> DirectFetchResult:
    """Fetch a URL with plain requests — no external API, no credits consumed."""
    if is_wayfair_url(url):
        return _fetch_wayfair(url)
    return _fetch_with_shared_session(url)
