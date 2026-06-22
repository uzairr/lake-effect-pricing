from django.test import SimpleTestCase

from prices.scrapers.config import DEFAULT_BACKOFF_SEQUENCE, ScraperConfig


class ScraperConfigTests(SimpleTestCase):
    def test_default_backoff_sequence(self):
        config = ScraperConfig()
        self.assertEqual(config.backoff_sequence, DEFAULT_BACKOFF_SEQUENCE)
        self.assertEqual(config.backoff_for_attempt(0), 5.0)
        self.assertEqual(config.backoff_for_attempt(4), 80.0)
        self.assertEqual(config.backoff_for_attempt(99), 80.0)

    def test_default_concurrency_and_delays(self):
        config = ScraperConfig()
        self.assertEqual(config.concurrency, 1)
        self.assertEqual(config.min_delay, 5.0)
        self.assertEqual(config.max_delay, 15.0)
        self.assertEqual(config.max_retries, 5)
