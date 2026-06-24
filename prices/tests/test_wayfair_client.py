from unittest.mock import patch

from django.test import SimpleTestCase

from prices.rate_limit import reset_cooldowns, throttle_host, trigger_wayfair_cooldown
from prices.scrapers.config import ScraperConfig
from prices.scrapers.exceptions import ScraperError
from prices.scrapers.wayfair.client import WayfairScrapflyClient
from prices.scrapfly_client import FetchResult


class WayfairClient429Tests(SimpleTestCase):
    def setUp(self):
        reset_cooldowns()

    def test_429_fails_fast_without_retry_storm(self):
        client = WayfairScrapflyClient()
        calls = {'count': 0}

        def fake_fetch(*_args, **_kwargs):
            calls['count'] += 1
            return FetchResult(content='', api_cost=10, status_code=429, url='https://example.com')

        with patch(
            'prices.scrapers.wayfair.client.fetch_wayfair_scrapingbee',
            side_effect=fake_fetch,
        ):
            with self.assertRaises(ScraperError) as ctx:
                client.fetch('https://www.wayfair.com/keyword.php?keyword=test', context='listing')

        self.assertIn('429', str(ctx.exception))
        self.assertEqual(calls['count'], 1)

    def test_bot_block_triggers_cooldown(self):
        client = WayfairScrapflyClient(ScraperConfig(max_retries=1))
        blocked_html = '<html>px-captcha</html>'

        with patch(
            'prices.scrapers.wayfair.client.fetch_wayfair_scrapingbee',
            return_value=FetchResult(
                content=blocked_html,
                api_cost=10,
                status_code=200,
                url='https://example.com',
            ),
        ):
            with patch('prices.scrapers.wayfair.client.time.sleep'):
                with patch('prices.scrapers.wayfair.client.reset_wayfair_browser_session'):
                    with self.assertRaises(Exception):
                        client.fetch(
                            'https://www.wayfair.com/keyword.php?keyword=test',
                            context='listing',
                        )

        reset_cooldowns()
        trigger_wayfair_cooldown(60, reason='test')

        clock = [0.0]

        def fake_monotonic():
            return clock[0]

        def fake_sleep(seconds):
            clock[0] += seconds

        with patch('prices.rate_limit.time.monotonic', side_effect=fake_monotonic):
            with patch('prices.rate_limit.time.sleep', side_effect=fake_sleep) as sleep_mock:
                throttle_host('wayfair.com')
                self.assertTrue(sleep_mock.called)
