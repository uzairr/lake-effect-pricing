from django.test import SimpleTestCase

from prices.scrape_log import append_entry, new_run_log, serialize_candidate_for_log


class ScrapeLogTests(SimpleTestCase):
    def test_append_entry_includes_candidate_details(self):
        log = new_run_log()
        candidates = [
            {
                'title': 'Test Sofa',
                'price': 499.99,
                'url': 'https://example.com/sofa',
                'sku': 'ABC-123',
                'identifiers': ['ABC-123', 'XYZ-9'],
                'manufacturer': 'Acme',
                'color': 'Gray',
                'collection': 'Metro',
            },
        ]
        append_entry(
            log,
            model='ABC-123',
            site='homemakers.com',
            search_url='https://example.com/search?q=sofa',
            candidate_count=1,
            candidates=candidates,
            matches=[],
        )

        entry = log['entries'][0]
        self.assertEqual(entry['candidate_count'], 1)
        self.assertEqual(len(entry['candidates']), 1)
        self.assertEqual(entry['candidates'][0]['title'], 'Test Sofa')
        self.assertEqual(entry['candidates'][0]['identifiers'], ['ABC-123', 'XYZ-9'])
        self.assertEqual(entry['candidates'][0]['manufacturer'], 'Acme')

    def test_append_entry_includes_semantic_scores(self):
        log = new_run_log()
        candidates = [
            {
                'title': 'Test Sofa',
                'price': 499.99,
                'url': 'https://example.com/sofa',
                'sku': None,
                'identifiers': [],
            },
        ]
        evaluations = [
            {
                'title': 'Test Sofa',
                'price': 499.99,
                'url': 'https://example.com/sofa',
                'sku_gate': False,
                'semantic_score': 0.74,
                'semantic_threshold': 0.82,
                'matched': False,
                'gate': None,
                'reject_reason': 'semantic_score 0.74 below threshold 0.82',
            },
        ]
        append_entry(
            log,
            model='ABC-123',
            site='wayfair.com',
            search_url='https://example.com/search?q=sofa',
            candidate_count=1,
            candidates=candidates,
            candidate_evaluations=evaluations,
            matches=[],
        )

        scored = log['entries'][0]['candidates'][0]
        self.assertEqual(scored['semantic_score'], 0.74)
        self.assertEqual(scored['semantic_threshold'], 0.82)
        self.assertFalse(scored['matched'])
        self.assertIn('below threshold', scored['reject_reason'])

    def test_serialize_candidate_for_log_omits_extra_fields(self):
        serialized = serialize_candidate_for_log({
            'title': 'Chair',
            'price': 100,
            'url': 'https://example.com/chair',
            'raw_html': '<div>...</div>',
        })
        self.assertEqual(serialized['title'], 'Chair')
        self.assertNotIn('raw_html', serialized)
        self.assertEqual(serialized['identifiers'], [])
