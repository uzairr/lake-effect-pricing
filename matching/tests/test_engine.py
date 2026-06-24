from decimal import Decimal
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from catalog.models import ClientProduct
from matching import engine
from matching import embedding
from matching.gates import gate_semantic, gate_sku

EMBEDDING_DIM = embedding.EMBEDDING_DIMENSIONS


class GateSkuTests(SimpleTestCase):
    def test_match_normalizes_sku(self):
        self.assertTrue(gate_sku.match('ABC-123', '', ['abc123']))

    def test_match_upc(self):
        self.assertTrue(gate_sku.match('other', 'MPN-99', ['mpn99']))

    def test_match_any_identifier_in_list(self):
        self.assertTrue(
            gate_sku.match('APG-19604-S4', '', ['qb1261196', 'APG19604S4'])
        )

    def test_match_repairs_excel_model_before_compare(self):
        self.assertTrue(
            gate_sku.match(
                '1934-01-01 0:00:00',
                '',
                ['1934-1'],
                short_description='1934-1 Fairview Cocktail Table',
            )
        )

    def test_no_match_empty_candidate(self):
        self.assertFalse(gate_sku.match('ABC', 'MPN', []))


class GateSemanticTests(SimpleTestCase):
    def test_cosine_similarity_identical_vectors(self):
        vector = [1.0] + [0.0] * (EMBEDDING_DIM - 1)
        similarity = gate_semantic.cosine_similarity(vector, vector)
        self.assertAlmostEqual(similarity, 1.0)

    def test_threshold_from_site_setting(self):
        self.assertEqual(gate_semantic.threshold_from_site_setting(82), 0.82)

    def test_client_embedding_prefers_stored_pgvector(self):
        stored = [1.0] + [0.0] * (EMBEDDING_DIM - 1)
        product = ClientProduct(embedding=stored)

        with patch('matching.gates.gate_semantic.embed_product') as embed_product:
            result = gate_semantic.client_embedding(product)

        embed_product.assert_not_called()
        self.assertEqual(result, stored)

    def test_client_embedding_falls_back_when_missing(self):
        product = ClientProduct(
            manufacturer='Ashley',
            model='1020108',
            short_description='Lyndeboro Oversized Accent Ottoman',
            embedding=None,
        )
        fallback = [0.5] + [0.0] * (EMBEDDING_DIM - 1)

        with patch(
            'matching.gates.gate_semantic.embed_product',
            return_value=fallback,
        ) as embed_product:
            result = gate_semantic.client_embedding(product)

        embed_product.assert_called_once_with(product)
        self.assertEqual(result, fallback)

    @patch('matching.gates.gate_semantic.embedding.embed_query', return_value=[0.5] + [0.0] * (EMBEDDING_DIM - 1))
    def test_score_candidate_uses_query_embedding(self, mock_embed_query):
        client_vector = [1.0] + [0.0] * (EMBEDDING_DIM - 1)
        candidate = {
            'title': 'Lyndeboro Oversized Accent Ottoman',
            'manufacturer': 'Ashley',
            'url': 'https://example.com/product',
        }

        score = gate_semantic.score_candidate(client_vector, candidate)

        mock_embed_query.assert_called_once()
        self.assertGreater(score, 0.0)

    @patch('matching.gates.gate_semantic.embedding.embed_document', return_value=[0.4] + [0.0] * (EMBEDDING_DIM - 1))
    def test_embed_product_uses_document_embedding(self, mock_embed_document):
        product = ClientProduct(
            manufacturer='Ashley',
            model='1020108',
            short_description='Lyndeboro Oversized Accent Ottoman',
            collection='Lyndeboro',
        )

        result = gate_semantic.embed_product(product)

        mock_embed_document.assert_called_once()
        self.assertEqual(len(result), EMBEDDING_DIM)


class EngineTests(TestCase):
    def setUp(self):
        self.client_product = ClientProduct.objects.create(
            model='1020108',
            upc='24052798043',
            short_description='Lyndeboro Oversized Accent Ottoman',
            manufacturer='Ashley',
            collection='Lyndeboro',
            price=Decimal('426.00'),
            embedding=[1.0] + [0.0] * (EMBEDDING_DIM - 1),
        )

    def test_exact_model_hit_skips_semantic(self):
        candidates = [
            {
                'title': 'Completely Different Product',
                'price': 426.00,
                'url': 'https://example.com/a',
                'sku': '1020108',
                'identifiers': ['1020108', 'B0TEST1020'],
            }
        ]

        with patch('matching.engine.gate_semantic.match') as semantic_match:
            results = engine.run(self.client_product, candidates)

        semantic_match.assert_not_called()
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['gate'], 'sku')
        self.assertEqual(results[0]['confidence'], 1.0)

    def test_semantic_hit_when_no_exact_model(self):
        candidates = [
            {
                'title': 'Lyndeboro Oversized Accent Ottoman',
                'price': 426.00,
                'url': 'https://example.com/b',
                'sku': '',
                'identifiers': [],
            }
        ]

        with patch(
            'matching.engine.gate_semantic.score_candidate',
            return_value=0.91,
        ):
            results = engine.run(self.client_product, candidates, semantic_threshold=82)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['gate'], 'semantic')
        self.assertEqual(results[0]['confidence'], 0.91)

    def test_sku_miss_still_runs_semantic_gate(self):
        candidates = [
            {
                'title': 'Lyndeboro Oversized Accent Ottoman',
                'price': 426.00,
                'url': 'https://example.com/b',
                'sku': '',
                'identifiers': [],
            }
        ]

        with patch('matching.engine.gate_sku.match', return_value=False), patch(
            'matching.engine.gate_semantic.score_candidate',
            return_value=0.88,
        ) as semantic_score:
            results = engine.run(self.client_product, candidates, semantic_threshold=82)

        semantic_score.assert_called_once()
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['gate'], 'semantic')

    def test_price_difference_still_runs_semantic_gate(self):
        candidates = [
            {
                'title': 'Lyndeboro Oversized Accent Ottoman',
                'price': 1000.00,
                'url': 'https://example.com/d',
                'sku': '',
            }
        ]

        with patch(
            'matching.engine.gate_semantic.score_candidate',
            return_value=0.91,
        ) as semantic_score:
            results = engine.run(self.client_product, candidates)

        semantic_score.assert_called_once()
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['gate'], 'semantic')

    def test_run_with_evaluations_includes_semantic_scores_for_rejects(self):
        candidates = [
            {
                'title': 'Lyndeboro Oversized Accent Ottoman',
                'price': 426.00,
                'url': 'https://example.com/b',
                'sku': '',
                'identifiers': [],
            }
        ]

        with patch('matching.engine.gate_sku.match', return_value=False), patch(
            'matching.engine.gate_semantic.score_candidate',
            return_value=0.74,
        ):
            matches, evaluations = engine.run_with_evaluations(
                self.client_product, candidates, semantic_threshold=82
            )

        self.assertEqual(matches, [])
        self.assertEqual(len(evaluations), 1)
        self.assertFalse(evaluations[0]['sku_gate'])
        self.assertEqual(evaluations[0]['semantic_score'], 0.74)
        self.assertEqual(evaluations[0]['semantic_threshold'], 0.82)
        self.assertFalse(evaluations[0]['matched'])
        self.assertIn('below threshold', evaluations[0]['reject_reason'])

    def test_no_match_returns_empty_list(self):
        candidates = [
            {
                'title': 'Unrelated Dining Table Set',
                'price': 426.00,
                'url': 'https://example.com/e',
                'sku': '',
            }
        ]

        with patch('matching.engine.gate_semantic.score_candidate', return_value=0.1):
            results = engine.run(self.client_product, candidates)

        self.assertEqual(results, [])

    def test_price_in_range_allows_zero_client_price(self):
        self.assertTrue(engine.price_in_range(Decimal('0.00'), Decimal('999.00')))
