from django.test import SimpleTestCase

from prices.parsers.identifiers import enrich_candidate, extract_identifiers_from_text


class IdentifierExtractionTests(SimpleTestCase):
    def test_extracts_ashley_item_number_from_text(self):
        text = 'Rawcliffe Sectional Item: 7361114 Parchment'
        self.assertIn('7361114', extract_identifiers_from_text(text))

    def test_extracts_model_number_label(self):
        text = 'Manufacturer Part Number: APG-19604-S4'
        self.assertIn('APG-19604-S4', extract_identifiers_from_text(text))

    def test_enrich_candidate_collects_multiple_identifiers(self):
        candidate = enrich_candidate({
            'title': 'Rawcliffe Sectional Item: APG-19604-S4',
            'price': 1999.0,
            'url': 'https://www.ashleyfurniture.com/p/rawcliffe/7361114.html',
            'sku': None,
        })
        self.assertIn('APG-19604-S4', candidate['identifiers'])
        self.assertIn('7361114', candidate['identifiers'])
        self.assertEqual(candidate['sku'], 'APG-19604-S4')
