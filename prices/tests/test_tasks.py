from decimal import Decimal

from django.test import TestCase, override_settings

from catalog.models import ClientProduct
from catalog.pilot_scope import load_pilot_models
from prices.tasks import _product_ids_for_scope


class TaskScopeTests(TestCase):
    def setUp(self):
        self.models = load_pilot_models()
        for index, model in enumerate(self.models[:3]):
            ClientProduct.objects.create(
                model=model,
                manufacturer='Ashley',
                short_description=f'Product {index}',
                price=Decimal('100.00'),
                collection='Test',
            )

    def test_pilot_only_returns_pilot_product_ids(self):
        ids = _product_ids_for_scope(pilot_only=True)
        self.assertEqual(len(ids), 3)

    @override_settings(SCRAPER_PILOT_ONLY=False)
    def test_full_scope_returns_all_products(self):
        ClientProduct.objects.create(
            model='NOT-PILOT',
            manufacturer='Other',
            short_description='Other product',
            price=Decimal('50.00'),
            collection='Test',
        )
        ids = _product_ids_for_scope(pilot_only=False)
        self.assertEqual(len(ids), 4)
