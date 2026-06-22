from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from catalog.models import ClientProduct
from competitors.models import CompetitorSite
from matching.models import MatchPair
from prices.models import PriceRecord, ScrapedProduct
from prices.writer import match_is_fresh, write_match


class WriteMatchTests(TestCase):
    def setUp(self):
        self.site = CompetitorSite.objects.create(
            name='homemakers.com',
            base_url='https://www.homemakers.com',
            search_url_tmpl='https://www.homemakers.com/search?q={query}',
        )
        self.product = ClientProduct.objects.create(
            model='1020108',
            manufacturer='Ashley',
            short_description='Lyndeboro Oversized Accent Ottoman',
            price=Decimal('426.00'),
        )
        self.detail = {
            'title': 'Ashley Lyndeboro Oversized Accent Ottoman',
            'price': 426.0,
            'url': 'https://www.homemakers.com/ashley-lyndeboro-oversized-accent-ottoman/1020108.html',
            'sku': '1020108',
            'description': 'Test description',
            'availability': 'in_stock',
            'images': [],
        }
        self.match = {'gate': 'sku', 'confidence': 1.0}

    def test_write_match_creates_records(self):
        pair = write_match(self.product, self.site, self.detail, self.match)

        self.assertEqual(ScrapedProduct.objects.count(), 1)
        self.assertEqual(PriceRecord.objects.count(), 1)
        self.assertEqual(MatchPair.objects.count(), 1)
        self.assertEqual(pair.matched_via, 'sku')
        self.assertEqual(pair.confidence, 1.0)
        self.assertEqual(pair.price_diff, Decimal('0.00'))
        self.assertEqual(pair.price_diff_pct, 0.0)

    def test_write_match_is_idempotent_for_match_pair(self):
        write_match(self.product, self.site, self.detail, self.match)
        write_match(self.product, self.site, self.detail, self.match)

        self.assertEqual(MatchPair.objects.count(), 1)
        self.assertEqual(ScrapedProduct.objects.count(), 1)
        self.assertEqual(PriceRecord.objects.count(), 2)

    def test_match_is_fresh_within_ttl(self):
        write_match(self.product, self.site, self.detail, self.match)
        self.assertTrue(match_is_fresh(self.product, self.site, self.detail['url']))

    def test_match_is_not_fresh_when_stale(self):
        pair = write_match(self.product, self.site, self.detail, self.match)
        pair.is_stale = True
        pair.save(update_fields=['is_stale'])
        self.assertFalse(match_is_fresh(self.product, self.site, self.detail['url']))

    def test_match_is_not_fresh_when_expired(self):
        pair = write_match(self.product, self.site, self.detail, self.match)
        pair.ttl_expires_at = timezone.now() - timedelta(hours=1)
        pair.save(update_fields=['ttl_expires_at'])
        self.assertFalse(match_is_fresh(self.product, self.site, self.detail['url']))
