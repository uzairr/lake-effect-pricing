from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, override_settings

from prices.scrapers.wayfair.browser import fetch_wayfair_scrapingbee
from prices.scrapingbee_client import FetchResult


@override_settings(SCRAPINGBEE_API_KEY='test-key')
class WayfairScrapingBeeFetchTests(SimpleTestCase):
    def test_uses_stealth_proxy_and_wait(self):
        good = FetchResult(
            content='<html><a href="/pdp/sofa.html">Sofa</a></html>',
            api_cost=75,
            status_code=200,
            url='https://www.wayfair.com/keyword.php?keyword=sofa',
        )

        with patch(
            'prices.scrapers.wayfair.browser.fetch_page_result',
            return_value=good,
        ) as fetch_mock:
            result = fetch_wayfair_scrapingbee(
                'https://www.wayfair.com/keyword.php?keyword=sofa',
                context='listing',
                session_id='abcd1234efgh5678',
                rendering_wait=8_000,
                auto_scroll=True,
            )

        fetch_mock.assert_called_once()
        _, kwargs = fetch_mock.call_args
        self.assertTrue(kwargs['stealth_proxy'])
        self.assertFalse(kwargs['premium_proxy'])
        self.assertEqual(kwargs['wait_ms'], 8_000)
        self.assertEqual(kwargs['country_code'], 'us')
        self.assertEqual(kwargs['session_id'], int('abcd1234', 16) % 2_147_483_647)
        self.assertEqual(result.api_cost, 75)
