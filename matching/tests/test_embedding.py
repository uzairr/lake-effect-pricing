from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, override_settings

from matching import embedding


class EmbeddingModuleTests(SimpleTestCase):
    def tearDown(self):
        embedding.reset_encoder()

    def test_constants(self):
        self.assertEqual(embedding.MODEL_NAME, 'google/embeddinggemma-300m')
        self.assertEqual(embedding.EMBEDDING_DIMENSIONS, 768)
        self.assertEqual(embedding.PROMPT_DOCUMENT, 'Retrieval-document')
        self.assertEqual(embedding.PROMPT_QUERY, 'Retrieval-query')

    @patch.dict('os.environ', {'HF_TOKEN': 'hf_test_token'}, clear=False)
    @patch('matching.embedding.SentenceTransformer')
    def test_embed_document_uses_document_prompt(self, mock_sentence_transformer):
        mock_model = MagicMock()
        mock_model.encode.return_value = [0.1] * embedding.EMBEDDING_DIMENSIONS
        mock_sentence_transformer.return_value = mock_model

        result = embedding.embed_document('Ashley accent ottoman')

        mock_sentence_transformer.assert_called_once_with(
            embedding.MODEL_NAME,
            token='hf_test_token',
        )
        mock_model.encode.assert_called_once_with(
            'Ashley accent ottoman',
            prompt_name=embedding.PROMPT_DOCUMENT,
        )
        self.assertEqual(len(result), embedding.EMBEDDING_DIMENSIONS)

    @patch.dict('os.environ', {'HF_TOKEN': 'hf_test_token'}, clear=False)
    @patch('matching.embedding.SentenceTransformer')
    def test_embed_query_uses_query_prompt(self, mock_sentence_transformer):
        mock_model = MagicMock()
        mock_model.encode.return_value = [0.2] * embedding.EMBEDDING_DIMENSIONS
        mock_sentence_transformer.return_value = mock_model
        embedding.reset_encoder()

        result = embedding.embed_query('competitor listing title')

        mock_model.encode.assert_called_once_with(
            'competitor listing title',
            prompt_name=embedding.PROMPT_QUERY,
        )
        self.assertEqual(len(result), embedding.EMBEDDING_DIMENSIONS)

    @patch.dict('os.environ', {}, clear=True)
    @override_settings(HF_TOKEN='')
    def test_get_encoder_requires_hf_token(self):
        with self.assertRaisesRegex(RuntimeError, 'HF_TOKEN'):
            embedding.get_encoder()

    @patch.dict('os.environ', {}, clear=True)
    @patch('matching.embedding.SentenceTransformer')
    def test_hf_token_reads_from_django_settings(self, mock_sentence_transformer):
        mock_model = MagicMock()
        mock_model.encode.return_value = [0.3] * embedding.EMBEDDING_DIMENSIONS
        mock_sentence_transformer.return_value = mock_model

        with self.settings(HF_TOKEN='hf_settings_token'):
            embedding.reset_encoder()
            result = embedding.embed_document('settings-backed token')

        mock_sentence_transformer.assert_called_once_with(
            embedding.MODEL_NAME,
            token='hf_settings_token',
        )
        self.assertEqual(len(result), embedding.EMBEDDING_DIMENSIONS)
