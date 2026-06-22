"""Jittered exponential backoff for HTTP 429 / 503 retries."""

from __future__ import annotations

import random
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone


def parse_retry_after_header(value: str | None) -> float | None:
    if not value:
        return None
    stripped = value.strip()
    try:
        return max(float(int(stripped)), 1.0)
    except ValueError:
        pass
    try:
        retry_at = parsedate_to_datetime(stripped)
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        delta = (retry_at - datetime.now(timezone.utc)).total_seconds()
        return max(delta, 1.0)
    except (TypeError, ValueError, OverflowError):
        return None


def jittered_backoff_seconds(
    attempt: int,
    *,
    base_seconds: float = 15.0,
    max_seconds: float = 180.0,
    retry_after: float | None = None,
) -> float:
    """Exponential backoff with jitter; honors Retry-After when provided."""
    if retry_after is not None:
        wait = min(max(retry_after, base_seconds), max_seconds)
    else:
        wait = min(base_seconds * (2 ** attempt), max_seconds)
    jitter = random.uniform(0, wait * 0.25)
    return wait + jitter
