import json
from decimal import Decimal
from pathlib import Path

from django.test import TestCase

from catalog.models import ClientProduct
from competitors.models import CompetitorSite
from matching.models import MatchPair
from prices.import_log import (
    build_detail_from_match,
    canonical_competitor_url,
    extract_entry_matches,
    import_pilot_scrape_log,
)
from prices.models import PriceRecord, ScrapedProduct


class ImportLogTests(TestCase):
    def setUp(self):
        self.site = CompetitorSite.objects.create(
            name='wayfair.com',
            base_url='https://www.wayfair.com',
            search_url_tmpl='https://www.wayfair.com/keyword.php?keyword={query}',
        )
        self.product = ClientProduct.objects.create(
            model='10241232',
            manufacturer='Tempur-pedic',
            short_description='Test mattress',
            price=Decimal('4599.00'),
        )

    def test_canonical_competitor_url_strips_wayfair_tracking(self):
        url = (
            'https://www.wayfair.com/bed-bath/pdp/foo.html?piid=123'
            '&auctionId=abc&trackingId=xyz&adTypeId=1'
        )
        canonical = canonical_competitor_url('wayfair.com', url)
        self.assertEqual(
            canonical,
            'https://www.wayfair.com/bed-bath/pdp/foo.html?piid=123',
        )

    def test_extract_entry_matches_prefers_matches_array(self):
        entry = {
            'matches': [{'title': 'A', 'price': 1, 'url': 'https://x', 'gate': 'semantic', 'confidence': 0.8}],
            'candidates': [{'matched': True, 'title': 'B', 'price': 2, 'url': 'https://y', 'gate': 'sku'}],
        }
        self.assertEqual(len(extract_entry_matches(entry)), 1)
        self.assertEqual(extract_entry_matches(entry)[0]['title'], 'A')

    def test_build_detail_from_match_uses_canonical_url(self):
        entry = {'site': 'wayfair.com', 'candidates': []}
        match = {
            'title': 'Mattress',
            'price': 100.0,
            'url': 'https://www.wayfair.com/bed-bath/pdp/foo.html?piid=1&auctionId=x',
            'gate': 'semantic',
            'confidence': 0.75,
        }
        detail = build_detail_from_match(entry, match)
        self.assertIn('piid=1', detail['url'])
        self.assertNotIn('auctionId', detail['url'])

    def test_import_pilot_scrape_log_writes_matches(self):
        log = {
            'finished_at': '2026-06-23T14:43:51.069069+00:00',
            'entries': [
                {
                    'model': '10241232',
                    'site': 'wayfair.com',
                    'matches': [
                        {
                            'title': 'TEMPUR-ProBreeze 12" Medium Mattress',
                            'price': 4599.0,
                            'url': 'https://www.wayfair.com/bed-bath/pdp/tempur-pedic-tempur-probreeze-12-medium-mattress-sbja1105.html?piid=89117901',
                            'gate': 'semantic',
                            'confidence': 0.7343,
                        },
                    ],
                    'candidates': [],
                },
            ],
        }
        result = import_pilot_scrape_log(log)
        self.assertEqual(result.written, 1)
        self.assertEqual(ScrapedProduct.objects.count(), 1)
        self.assertEqual(PriceRecord.objects.count(), 1)
        self.assertEqual(MatchPair.objects.count(), 1)

    def test_import_from_fixture_log_file(self):
        log_path = Path(__file__).resolve().parents[1] / 'logs' / 'pilot_scrape_20260623T144351Z.json'
        if not log_path.is_file():
            self.skipTest('pilot scrape log fixture not present')

        for model in {'10241232', '10241251', '10241261', '10241262', '53001330'}:
            ClientProduct.objects.get_or_create(
                model=model,
                defaults={
                    'manufacturer': 'Tempur-pedic',
                    'short_description': f'Pilot {model}',
                    'price': Decimal('1000.00'),
                },
            )

        log = json.loads(log_path.read_text(encoding='utf-8'))
        result = import_pilot_scrape_log(log, force=True)
        self.assertEqual(result.written, 9)
        self.assertEqual(MatchPair.objects.count(), 9)
