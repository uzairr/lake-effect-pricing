"""Sticky ScrapingBee session for coherent Wayfair listing → detail visits."""

from __future__ import annotations

import threading
import uuid

_lock = threading.Lock()
_session_id: str | None = None


def get_wayfair_browser_session() -> str:
    """Return the active Wayfair ScrapingBee session id, creating one if needed."""
    global _session_id
    with _lock:
        if _session_id is None:
            _session_id = uuid.uuid4().hex
        return _session_id


def reset_wayfair_browser_session() -> None:
    """Drop the ScrapingBee session after a block/429 so the next fetch starts fresh."""
    global _session_id
    with _lock:
        _session_id = None
