from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from catalog.models import ClientProduct
from competitors.models import CompetitorSite
from matching.models import MatchPair
from prices.models import PriceRecord, ScrapedProduct


class ScrapedProductsUiTests(TestCase):
    def test_products_page_renders(self):
        site = CompetitorSite.objects.create(
            name='amazon.com',
            base_url='https://amazon.com',
            search_url_tmpl='https://amazon.com/s?k={query}',
            scrape_provider='serpapi',
            is_active=True,
        )
        sp = ScrapedProduct.objects.create(
            competitor_site=site,
            url='https://amazon.com/dp/TEST',
            title='Test Product',
            sku='SKU1',
        )
        PriceRecord.objects.create(
            scraped_product=sp,
            price='199.99',
            scraped_at=timezone.now(),
            ttl_expires_at=timezone.now() + timedelta(hours=24),
            is_stale=False,
        )

        resp = self.client.get(reverse('scraped-products'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Lake Effect Furniture')
        self.assertContains(resp, 'Model number')
        self.assertContains(resp, 'Test Product')
        self.assertNotContains(resp, '0.90')

    def test_matched_only_filter(self):
        site = CompetitorSite.objects.create(
            name='wayfair.com',
            base_url='https://wayfair.com',
            search_url_tmpl='https://wayfair.com/keyword.php?keyword={query}',
            scrape_provider='scrapfly',
            is_active=True,
        )
        product = ClientProduct.objects.create(
            manufacturer='ACME',
            model='M-1',
            short_description='Chair',
            price='100.00',
        )
        sp = ScrapedProduct.objects.create(
            competitor_site=site,
            url='https://wayfair.com/p/123',
            title='Chair on Wayfair',
            sku='',
        )
        MatchPair.objects.create(
            client_product=product,
            competitor_site=site,
            competitor_url=sp.url,
            competitor_title=sp.title,
            competitor_price='120.00',
            matched_via='semantic',
            confidence=0.9,
            price_diff='20.00',
            price_diff_pct=20.0,
            scraped_at=timezone.now(),
            ttl_expires_at=timezone.now() + timedelta(hours=24),
            is_stale=False,
        )

        resp = self.client.get(reverse('scraped-products'), {'matched_only': '1'})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Chair on Wayfair')

