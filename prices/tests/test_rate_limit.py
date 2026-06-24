import time
from unittest.mock import patch

from django.test import SimpleTestCase

from prices.rate_limit import TokenBucket, reset_cooldowns, throttle_host, trigger_wayfair_cooldown


class TokenBucketTests(SimpleTestCase):
    def test_acquire_waits_when_tokens_exhausted(self):
        bucket = TokenBucket(2.0, burst=1)
        start = time.monotonic()
        bucket.acquire()
        bucket.acquire()
        elapsed = time.monotonic() - start
        self.assertGreaterEqual(elapsed, 0.4)


class WayfairCooldownTests(SimpleTestCase):
    def setUp(self):
        reset_cooldowns()

    def test_cooldown_delays_subsequent_throttle(self):
        trigger_wayfair_cooldown(1, reason='test')
        clock = [0.0]

        def fake_monotonic():
            return clock[0]

        def fake_sleep(seconds):
            clock[0] += seconds

        with patch('prices.rate_limit.time.monotonic', side_effect=fake_monotonic):
            with patch('prices.rate_limit.time.sleep', side_effect=fake_sleep) as sleep_mock:
                throttle_host('wayfair.com')
                self.assertTrue(sleep_mock.called)
