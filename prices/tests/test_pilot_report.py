import json
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from prices.pilot_report import aggregate_log_per_site, load_scrape_log, render_markdown


class PilotReportTests(SimpleTestCase):
    def test_aggregate_log_per_site(self):
        log = {
            'entries': [
                {
                    'site': 'homemakers.com',
                    'candidate_count': 3,
                    'matches': [
                        {'gate': 'sku'},
                        {'gate': 'fuzzy'},
                    ],
                },
                {
                    'site': 'homemakers.com',
                    'candidate_count': 2,
                    'matches': [],
                    'error': 'timeout',
                },
            ],
        }
        per_site = aggregate_log_per_site(log)
        stats = per_site['homemakers.com']
        self.assertEqual(stats.listing_fetches, 2)
        self.assertEqual(stats.failed_fetches, 1)
        self.assertEqual(stats.candidates, 5)
        self.assertEqual(stats.matches, 2)
        self.assertEqual(stats.matches_by_gate['sku'], 1)
        self.assertEqual(stats.matches_by_gate['fuzzy'], 1)

    def test_render_markdown_includes_sections(self):
        report = {
            'generated_at': '2026-06-15T00:00:00+00:00',
            'catalog': type('C', (), {
                'total_products': 100,
                'pilot_products': 10,
                'pilot_in_db': 10,
                'embeddings_count': 100,
                'embeddings_pct': 100.0,
            })(),
            'latest_log': 'test.json',
            'latest_log_summary': {'total_fetches': 30, 'successful_fetches': 30, 'failed_fetches': 0},
            'per_site': {},
            'credit_summary': type('CS', (), {'total_credits': 0, 'per_log': []})(),
            'match_sample': [],
            'unmatched': [{
                'model': '999',
                'manufacturer': 'Test',
                'short_description': 'Item',
                'price': '10.00',
            }],
            'db_counts': {
                'scraped_products': 0,
                'price_records': 0,
                'match_pairs': 0,
                'pilot_match_pairs': 0,
            },
            'site_configs': [],
            'recommendations': ['Run live scrape when ready.'],
        }
        md = render_markdown(report)
        self.assertIn('## 1. Catalog stats', md)
        self.assertIn('## 4. Unmatched pilot products', md)
        self.assertIn('999', md)

    def test_load_scrape_log_from_fixture_file(self):
        sample = {
            'entries': [],
            'summary': {'scrapfly_credits': 5},
        }
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as tmp:
            json.dump(sample, tmp)
            path = Path(tmp.name)
        try:
            loaded = load_scrape_log(path)
            self.assertEqual(loaded['summary']['scrapfly_credits'], 5)
        finally:
            path.unlink()
