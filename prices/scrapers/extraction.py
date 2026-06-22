from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


@dataclass
class CapturedApiResponse:
    url: str
    status: int
    content_type: str
    body: dict | list | None


@dataclass
class PageExtraction:
    url: str
    html: str
    status_code: int
    api_responses: list[CapturedApiResponse] = field(default_factory=list)
    attempts: int = 1

    @property
    def soup(self) -> BeautifulSoup:
        return BeautifulSoup(self.html, 'lxml')

    @property
    def api_payloads(self) -> list[dict | list]:
        return [entry.body for entry in self.api_responses if entry.body is not None]


def extract_from_html(
    html: str,
    *,
    url: str,
    status_code: int,
    attempts: int = 1,
) -> PageExtraction:
    """Build a PageExtraction from Scrapfly/requests HTML for BeautifulSoup parsing."""
    api_responses = _extract_embedded_json(html, page_url=url)

    logger.info(
        'Extraction url=%s status=%s html_bytes=%s embedded_json=%s attempts=%s',
        url,
        status_code,
        len(html),
        len(api_responses),
        attempts,
    )
    return PageExtraction(
        url=url,
        html=html,
        status_code=status_code,
        api_responses=api_responses,
        attempts=attempts,
    )


def _extract_embedded_json(html: str, *, page_url: str) -> list[CapturedApiResponse]:
    """Pull structured JSON-LD / inline JSON blobs from rendered HTML."""
    soup = BeautifulSoup(html, 'lxml')
    captured: list[CapturedApiResponse] = []

    for script in soup.select('script[type="application/ld+json"], script[type="application/json"]'):
        if not script.string:
            continue
        try:
            body = json.loads(script.string)
        except json.JSONDecodeError:
            continue
        captured.append(
            CapturedApiResponse(
                url=page_url,
                status=200,
                content_type='application/json',
                body=body,
            )
        )
    return captured
