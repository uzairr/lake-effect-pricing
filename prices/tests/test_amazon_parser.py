import json
from pathlib import Path

from django.test import SimpleTestCase

from prices.parsers.amazon import AmazonParser

FIXTURES = Path(__file__).resolve().parents[1] / 'fixtures'


class AmazonParserTests(SimpleTestCase):
    def setUp(self):
        self.parser = AmazonParser()

    def test_parse_listing_from_fixture(self):
        payload = json.loads((FIXTURES / 'sample_listing_amazon.json').read_text(encoding='utf-8'))
        candidates = self.parser.parse_listing(payload)
        self.assertGreaterEqual(len(candidates), 1)
        self.assertEqual(candidates[0]['sku'], '1020108')
        self.assertGreater(candidates[0]['price'], 0)

    def test_parse_detail_from_fixture(self):
        payload = json.loads((FIXTURES / 'sample_detail_amazon.json').read_text(encoding='utf-8'))
        detail = self.parser.parse_detail(payload)
        self.assertIn('Lyndeboro', detail['title'])
        self.assertEqual(detail['sku'], '1020108')
        self.assertGreater(detail['price'], 0)
        self.assertIn('M249-AC', detail.get('identifiers', []))
