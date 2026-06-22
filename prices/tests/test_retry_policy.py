from django.test import SimpleTestCase

from prices.retry_policy import jittered_backoff_seconds, parse_retry_after_header


class RetryPolicyTests(SimpleTestCase):
    def test_parse_retry_after_seconds(self):
        self.assertEqual(parse_retry_after_header('45'), 45.0)

    def test_parse_retry_after_missing(self):
        self.assertIsNone(parse_retry_after_header(None))

    def test_jittered_backoff_honors_retry_after(self):
        wait = jittered_backoff_seconds(
            0,
            base_seconds=15.0,
            max_seconds=180.0,
            retry_after=60.0,
        )
        self.assertGreaterEqual(wait, 60.0)
        self.assertLessEqual(wait, 75.0)

    def test_jittered_backoff_exponential(self):
        wait = jittered_backoff_seconds(
            2,
            base_seconds=10.0,
            max_seconds=180.0,
        )
        self.assertGreaterEqual(wait, 40.0)
        self.assertLessEqual(wait, 50.0)
