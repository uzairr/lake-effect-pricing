from django.test import SimpleTestCase, override_settings

from prices.serpapi_client import extract_asin


class SerpApiClientTests(SimpleTestCase):
    def test_extract_asin_from_url(self):
        url = 'https://www.amazon.com/dp/B0TEST1020/ref=sr_1_1'
        self.assertEqual(extract_asin(url), 'B0TEST1020')

    def test_extract_asin_from_raw(self):
        self.assertEqual(extract_asin('B0TEST1020'), 'B0TEST1020')
