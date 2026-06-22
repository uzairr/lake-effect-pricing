from unittest.mock import MagicMock

from django.test import SimpleTestCase

from prices.direct_client import (
    build_wayfair_headers,
    parse_retry_after,
    retry_wait_seconds,
)


class WayfairHeaderTests(SimpleTestCase):
    def test_search_headers_use_same_origin_and_homepage_referer(self):
        url = 'https://www.wayfair.com/keyword.php?keyword=Flexsteel+Sofa'
        headers = build_wayfair_headers(url)

        self.assertEqual(headers['Sec-Fetch-Site'], 'same-origin')
        self.assertEqual(headers['Referer'], 'https://www.wayfair.com/')
        self.assertIn('sec-ch-ua', headers)
        self.assertIn('Chrome/124', headers['User-Agent'])

    def test_pdp_headers_use_search_referer(self):
        url = 'https://www.wayfair.com/furniture/pdp/flexsteel-sofa-xtya1534.html'
        headers = build_wayfair_headers(url)

        self.assertEqual(headers['Sec-Fetch-Site'], 'same-origin')
        self.assertEqual(headers['Referer'], 'https://www.wayfair.com/keyword.php?keyword=')


class RetryAfterTests(SimpleTestCase):
    def test_parse_retry_after_integer(self):
        response = MagicMock()
        response.headers = {'Retry-After': '45'}
        self.assertEqual(parse_retry_after(response), 45)

    def test_parse_retry_after_missing(self):
        response = MagicMock()
        response.headers = {}
        self.assertIsNone(parse_retry_after(response))

    def test_retry_wait_uses_retry_after_header(self):
        response = MagicMock()
        response.headers = {'Retry-After': '60'}
        wait = retry_wait_seconds(
            response,
            attempt=0,
            base_seconds=15,
            min_seconds=15,
            max_seconds=120,
        )
        self.assertEqual(wait, 60)

    def test_retry_wait_exponential_without_header(self):
        response = MagicMock()
        response.headers = {}
        wait = retry_wait_seconds(
            response,
            attempt=2,
            base_seconds=15,
            min_seconds=15,
            max_seconds=120,
        )
        self.assertGreaterEqual(wait, 60)
        self.assertLessEqual(wait, 75)
