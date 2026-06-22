from pathlib import Path

from django.test import SimpleTestCase

from prices.parsers.homemakers import HomemakersParser
from prices.parsers.sofas_and_sectionals import SofasAndSectionalsParser
from prices.parsers.wayfair import WayfairParser

FIXTURES = Path(__file__).resolve().parents[1] / 'fixtures'


class SofasAndSectionalsParserTests(SimpleTestCase):
    def setUp(self):
        self.parser = SofasAndSectionalsParser()
        self.fixture_path = FIXTURES / 'sample_listing_sofas.html'

    def test_parse_listing_from_fixture(self):
        if not self.fixture_path.exists():
            self.skipTest('sample_listing_sofas.html not saved yet')
        html = self.fixture_path.read_text(encoding='utf-8')
        candidates = self.parser.parse_listing(html)

        self.assertGreaterEqual(len(candidates), 1)
        first = candidates[0]
        self.assertIn('title', first)
        self.assertIn('price', first)
        self.assertIn('url', first)
        self.assertGreater(first['price'], 0)
        self.assertIn('sofasandsectionals.com', first['url'])


class HomemakersParserTests(SimpleTestCase):
    def setUp(self):
        self.parser = HomemakersParser()
        self.fixture_path = FIXTURES / 'sample_listing_homemakers.html'

    def test_parse_listing_from_fixture(self):
        if not self.fixture_path.exists():
            self.skipTest('sample_listing_homemakers.html not saved yet')
        html = self.fixture_path.read_text(encoding='utf-8')
        candidates = self.parser.parse_listing(html)

        self.assertGreaterEqual(len(candidates), 1)
        first = candidates[0]
        self.assertIn('title', first)
        self.assertIn('price', first)
        self.assertIn('url', first)
        self.assertGreater(first['price'], 0)
        self.assertIn('homemakers.com', first['url'])


class WayfairParserTests(SimpleTestCase):
    def setUp(self):
        self.parser = WayfairParser()
        self.fixture_path = FIXTURES / 'sample_listing_wayfair.html'

    def test_parse_listing_from_fixture(self):
        if not self.fixture_path.exists():
            self.skipTest('sample_listing_wayfair.html not saved yet')
        html = self.fixture_path.read_text(encoding='utf-8')
        candidates = self.parser.parse_listing(html)

        self.assertGreaterEqual(len(candidates), 1)
        first = candidates[0]
        self.assertIn('title', first)
        self.assertIn('price', first)
        self.assertIn('url', first)
        self.assertGreater(first['price'], 0)
        self.assertIn('wayfair.com', first['url'])
        self.assertIn('/pdp/', first['url'])


class WayfairBlockDetectionTests(SimpleTestCase):
    def test_fixture_is_not_blocked(self):
        fixture_path = FIXTURES / 'sample_listing_wayfair.html'
        if not fixture_path.exists():
            self.skipTest('sample_listing_wayfair.html not saved yet')
        from prices.parsers.wayfair import is_wayfair_blocked

        html = fixture_path.read_text(encoding='utf-8')
        self.assertFalse(is_wayfair_blocked(html))

    def test_perimeterx_page_is_blocked(self):
        from prices.parsers.wayfair import is_wayfair_blocked

        html = (
            '<html><head><meta name="description" content="px-captcha"></head>'
            '<body>Access to this page has been denied</body></html>'
        )
        self.assertTrue(is_wayfair_blocked(html))
