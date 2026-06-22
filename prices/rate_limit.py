"""Proactive per-host request throttling to avoid triggering HTTP 429."""

from __future__ import annotations

import threading
import time

_lock = threading.Lock()
_limiters: dict[str, TokenBucket] = {}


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


# Conservative pacing for IP-based rate limits (1 listing / 60s, detail / 45s).
HOST_RATE_LIMITS: dict[str, tuple[float, int]] = {
    'wayfair.com': (1 / 60, 1),
    'wayfair.com:detail': (1 / 45, 1),
}


def get_rate_limiter(key: str) -> TokenBucket:
    with _lock:
        limiter = _limiters.get(key)
        if limiter is None:
            rate, burst = HOST_RATE_LIMITS.get(key, (0.5, 1))
            limiter = TokenBucket(rate, burst=burst)
            _limiters[key] = limiter
        return limiter


def throttle_host(host_key: str) -> None:
    get_rate_limiter(host_key).acquire()
