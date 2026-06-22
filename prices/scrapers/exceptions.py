from __future__ import annotations


class ScraperError(Exception):
    """Base scraper failure."""


class AccessDeniedError(ScraperError):
    """HTTP 403 or equivalent access block."""


class RateLimitError(ScraperError):
    """HTTP 429 after exhausting retries."""

    def __init__(self, url: str, *, attempts: int) -> None:
        super().__init__(f'Rate limited (429) on {url} after {attempts} attempts')
        self.url = url
        self.attempts = attempts


class NavigationTimeoutError(ScraperError):
    """Page navigation exceeded the configured timeout."""


class BotBlockError(ScraperError):
    """Anti-bot page detected in rendered content."""


class PageCrashError(ScraperError):
    """Browser tab or page crashed during navigation."""


class SelectorNotFoundError(ScraperError):
    """Expected DOM selector was not present after render."""

    def __init__(self, selector: str, *, url: str = '') -> None:
        message = f'Selector not found: {selector}'
        if url:
            message = f'{message} (url={url})'
        super().__init__(message)
        self.selector = selector
        self.url = url
