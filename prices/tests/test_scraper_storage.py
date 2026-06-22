import json
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import SimpleTestCase

from prices.scrapers.storage import export_csv, save_json


class ScraperStorageTests(SimpleTestCase):
    def test_save_json_wraps_payload(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'out.json'
            save_json([{'title': 'Sofa', 'price': 999.0}], path)
            payload = json.loads(path.read_text(encoding='utf-8'))
            self.assertIn('scraped_at', payload)
            self.assertEqual(payload['data'][0]['title'], 'Sofa')

    def test_export_csv_flattens_nested_values(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'out.csv'
            export_csv(
                [{'title': 'Sofa', 'images': ['a.jpg', 'b.jpg'], 'price': 999.0}],
                path,
            )
            text = path.read_text(encoding='utf-8')
            self.assertIn('title,images,price', text)
            self.assertIn('Sofa', text)
            self.assertIn('a.jpg', text)
