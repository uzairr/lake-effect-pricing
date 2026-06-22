import time

from django.test import SimpleTestCase

from prices.rate_limit import TokenBucket


class TokenBucketTests(SimpleTestCase):
    def test_acquire_waits_when_tokens_exhausted(self):
        bucket = TokenBucket(2.0, burst=1)
        start = time.monotonic()
        bucket.acquire()
        bucket.acquire()
        elapsed = time.monotonic() - start
        self.assertGreaterEqual(elapsed, 0.4)
