from decimal import Decimal

from django.test import TestCase

from catalog.models import ClientProduct
from competitors.models import CompetitorSite
from matching.embedding import EMBEDDING_DIMENSIONS
from prices.pipeline import scrape_site_for_product


class PipelineDryRunTests(TestCase):
    def setUp(self):
        self.site = CompetitorSite.objects.create(
            name='amazon.com',
            base_url='https://www.amazon.com',
            search_url_tmpl='',
            scrape_provider='serpapi',
        )
        self.product = ClientProduct.objects.create(
            model='1020108',
            manufacturer='Ashley',
            short_description='Lyndeboro Oversized Accent Ottoman',
            price=Decimal('426.00'),
            collection='Ottoman',
            embedding=[1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1),
        )

    def test_dry_run_amazon_listing_and_detail(self):
        result = scrape_site_for_product(
            self.site,
            self.product,
            dry_run=True,
            skip_detail=False,
            write_db=True,
        )
        self.assertIsNone(result.error)
        self.assertGreaterEqual(result.candidate_count, 1)
        self.assertGreaterEqual(len(result.matches), 1)
