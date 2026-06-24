"""Proactive per-host request throttling to avoid triggering HTTP 429."""

from __future__ import annotations

import logging
import threading
import time

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_limiters: dict[str, TokenBucket] = {}
_cooldown_until: dict[str, float] = {}


class TokenBucket:
    """Smooth request pacing — one token refills at `rate_per_second`, up to `burst`."""

    def __init__(self, rate_per_second: float, *, burst: int = 1) -> None:
        self.rate_per_second = rate_per_second
        self.burst = burst
        self._tokens = float(burst)
        self._last_refill = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        with self._lock:
            while True:
                now = time.monotonic()
                elapsed = now - self._last_refill
                self._tokens = min(self.burst, self._tokens + elapsed * self.rate_per_second)
                self._last_refill = now
                if self._tokens >= 1:
                    self._tokens -= 1
                    return
                wait_seconds = (1 - self._tokens) / self.rate_per_second
                time.sleep(wait_seconds)


# Conservative pacing for Wayfair (listing ~90s, detail ~60s between requests).
HOST_RATE_LIMITS: dict[str, tuple[float, int]] = {
    'wayfair.com': (1 / 90, 1),
    'wayfair.com:detail': (1 / 60, 1),
}

WAYFAIR_COOLDOWN_KEY = 'wayfair.com'
WAYFAIR_COOLDOWN_SECONDS_429 = 300
WAYFAIR_COOLDOWN_SECONDS_BLOCK = 180


def get_rate_limiter(key: str) -> TokenBucket:
    with _lock:
        limiter = _limiters.get(key)
        if limiter is None:
            rate, burst = HOST_RATE_LIMITS.get(key, (0.5, 1))
            limiter = TokenBucket(rate, burst=burst)
            _limiters[key] = limiter
        return limiter


def _wait_for_cooldown(host_key: str) -> None:
    """Pause until any active cooldown for this host expires."""
    while True:
        with _lock:
            until = _cooldown_until.get(host_key, 0.0)
        remaining = until - time.monotonic()
        if remaining <= 0:
            return
        logger.warning(
            'Wayfair cooldown active for %ss (%s); waiting before next request',
            int(remaining) + 1,
            host_key,
        )
        time.sleep(min(remaining, 30))


def trigger_wayfair_cooldown(seconds: int, *, reason: str) -> None:
    """Back off all Wayfair requests after a 429 or bot-block response."""
    until = time.monotonic() + seconds
    with _lock:
        current = _cooldown_until.get(WAYFAIR_COOLDOWN_KEY, 0.0)
        _cooldown_until[WAYFAIR_COOLDOWN_KEY] = max(current, until)
    logger.warning('Wayfair cooldown triggered for %ss (%s)', seconds, reason)


def reset_cooldowns() -> None:
    """Clear active cooldowns (for tests)."""
    with _lock:
        _cooldown_until.clear()


def throttle_host(host_key: str) -> None:
    if host_key.startswith('wayfair.com'):
        _wait_for_cooldown(WAYFAIR_COOLDOWN_KEY)
    get_rate_limiter(host_key).acquire()
