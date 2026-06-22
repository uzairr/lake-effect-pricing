from django.test import SimpleTestCase

from prices.parsers.one_stop_bedrooms import OneStopBedroomsParser

SAMPLE_HTML = """
<html><body>
<div data-id="search__product" data-ext-sku="qb1261196">
  <a href="/rawcliffe-parchment-oversized-accent-ottoman">
    Rawcliffe Parchment Oversized Accent Ottoman Summer Event Ashley Furniture
    Web ID: qb1261196 Rawcliffe Parchment Oversized Accent Ottoman 62 $523.05 $663.77
  </a>
</div>
</body></html>
"""


class OneStopBedroomsParserTests(SimpleTestCase):
    def test_parse_listing_nuxt_product_tile(self):
        parser = OneStopBedroomsParser()
        candidates = parser.parse_listing(SAMPLE_HTML)
        self.assertEqual(len(candidates), 1)
        self.assertIn('qb1261196', candidates[0]['identifiers'])
        self.assertEqual(candidates[0]['price'], 523.05)
        self.assertIn('1stopbedrooms.com', candidates[0]['url'])
