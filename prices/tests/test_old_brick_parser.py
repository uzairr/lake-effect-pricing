from pathlib import Path

from django.test import SimpleTestCase

from prices.parsers.old_brick import OldBrickParser

FIXTURES = Path(__file__).resolve().parents[1] / 'fixtures'


class OldBrickParserTests(SimpleTestCase):
    def setUp(self):
        self.parser = OldBrickParser()

    def test_parse_listing_from_fixture(self):
        html = (FIXTURES / 'sample_listing_old_brick.html').read_text(encoding='utf-8')
        candidates = self.parser.parse_listing(html)

        self.assertGreaterEqual(len(candidates), 1)
        first = candidates[0]
        self.assertIn('title', first)
        self.assertIn('price', first)
        self.assertIn('url', first)
        self.assertGreater(first['price'], 0)
        self.assertTrue(first['url'].startswith('https://'))

    def test_parse_detail_from_fixture(self):
        html = (FIXTURES / 'sample_detail_old_brick.html').read_text(encoding='utf-8')
        detail = self.parser.parse_detail(html)

        self.assertIn('Whitlock', detail['title'])
        self.assertEqual(detail['sku'], '2770438')
        self.assertGreater(detail['price'], 0)
        self.assertTrue(detail['description'])
