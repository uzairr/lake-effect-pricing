from django.test import SimpleTestCase

from matching.utils.preprocessor import (
    candidate_embedding_text,
    embedding_text,
    infer_manufacturer_from_url,
    is_broken_model,
    sanitize_model,
    should_include_model_in_embedding,
)


class SanitizeModelTests(SimpleTestCase):
    def test_repairs_excel_datetime_from_description(self):
        self.assertEqual(
            sanitize_model('1934-01-01 0:00:00', '1934-1 Fairview Cocktail Table 50X28X18.5 Ash'),
            '1934-1',
        )

    def test_repairs_multi_segment_model(self):
        self.assertEqual(
            sanitize_model('2580-04-01 0:00:00', '2580-04 Ritzy RAF Corner Sofa'),
            '2580-04',
        )

    def test_leaves_valid_numeric_model_unchanged(self):
        self.assertEqual(sanitize_model('1020108', 'Lyndeboro Oversized Accent Ottoman'), '1020108')

    def test_is_broken_model_detects_excel_artifact(self):
        self.assertTrue(is_broken_model('1934-01-01 0:00:00'))
        self.assertFalse(is_broken_model('1934-1'))


class EmbeddingTextTests(SimpleTestCase):
    def test_includes_repaired_model_not_excel_artifact(self):
        text = embedding_text(
            'Ashley',
            '1934-01-01 0:00:00',
            '1934-1 Fairview Cocktail Table 50X28X18.5 Ash',
            collection='Fairview',
        )
        self.assertIn('1934', text)
        self.assertIn('1', text)
        self.assertNotIn('0 00 00', text)

    def test_includes_manufacturer_model_and_description(self):
        text = embedding_text(
            'Ashley',
            '1020108',
            'Lyndeboro Oversized Accent Ottoman',
        )
        self.assertIn('lyndeboro', text)
        self.assertIn('1020108', text)

    def test_candidate_embedding_includes_identifiers(self):
        text = candidate_embedding_text(
            'Ashley Lyndeboro Ottoman',
            identifiers=['1020108'],
            manufacturer='Ashley',
            collection='Lyndeboro',
            color='Parchment',
        )
        self.assertIn('1020108', text)
        self.assertIn('lyndeboro', text)
        self.assertIn('parchment', text)

    def test_skips_opaque_numeric_model_in_client_embedding(self):
        self.assertFalse(should_include_model_in_embedding('10238261'))
        self.assertTrue(should_include_model_in_embedding('1020108'))
        text = embedding_text(
            'Tempur-pedic',
            '10238261',
            'Tempur-LuxeBreeze Medium Hybrid King',
            collection='TEMPUR-Breeze',
        )
        self.assertNotIn('10238261', text)
        self.assertIn('luxebreeze', text)
        self.assertNotIn('king', text)

    def test_candidate_embedding_uses_wayfair_url_slug_and_manufacturer(self):
        url = (
            'https://www.wayfair.com/bed-bath/pdp/'
            'tempur-pedic-tempur-luxebreeze-13-medium-hybrid-mattress-sbja1103.html'
        )
        text = candidate_embedding_text(
            'TEMPUR-LuxeBreeze 13 Medium Hybrid Mattress',
            url=url,
        )
        self.assertIn('tempur', text)
        self.assertIn('pedic', text)
        self.assertIn('luxebreeze', text)
        self.assertNotIn('mattress', text)
        self.assertNotIn('sbja1103', text)

    def test_infer_manufacturer_from_wayfair_url(self):
        url = 'https://www.wayfair.com/bed-bath/pdp/tempur-pedic-tempur-luxebreeze-13-medium-hybrid-mattress-sbja1103.html'
        self.assertEqual(infer_manufacturer_from_url(url), 'Tempur-pedic')
