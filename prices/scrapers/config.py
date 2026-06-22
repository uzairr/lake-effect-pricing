from __future__ import annotations

from dataclasses import dataclass, field

DEFAULT_BACKOFF_SEQUENCE: tuple[float, ...] = (5.0, 10.0, 20.0, 40.0, 80.0)


@dataclass
class ScraperConfig:
    max_retries: int = 5
    min_delay: float = 5.0
    max_delay: float = 15.0
    concurrency: int = 1
    timeout: float = 60.0
    backoff_sequence: tuple[float, ...] = field(default_factory=lambda: DEFAULT_BACKOFF_SEQUENCE)

    def backoff_for_attempt(self, attempt: int) -> float:
        """Return wait seconds for a zero-based retry attempt."""
        if attempt < len(self.backoff_sequence):
            return self.backoff_sequence[attempt]
        return self.backoff_sequence[-1]
