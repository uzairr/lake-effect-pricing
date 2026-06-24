"""Smoke test for local EmbeddingGemma setup. Run: python scripts/embeddinggemma_smoke_test.py"""
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
os.chdir(PROJECT_ROOT)

from dotenv import load_dotenv

load_dotenv(PROJECT_ROOT / '.env')

MODEL_NAME = 'google/embeddinggemma-300m'
EMBEDDING_DIMENSIONS = 768


def main() -> int:
    token = (os.environ.get('HF_TOKEN') or '').strip()
    if not token:
        print('FAIL: HF_TOKEN is not set in .env')
        return 1

    try:
        from huggingface_hub import login
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        print(f'FAIL: missing dependency: {exc}')
        return 1

    print('Phase 0/1 EmbeddingGemma smoke test')
    print('=' * 60)
    print(f'Model: {MODEL_NAME}')
    print(f'Expected dimensions: {EMBEDDING_DIMENSIONS}')

    login(token=token, add_to_git_credential=False)
    print('HF_TOKEN: present (authenticated)')

    model = SentenceTransformer(MODEL_NAME, token=token)
    document_vector = model.encode(
        'Ashley Lyndeboro oversized accent ottoman',
        prompt_name='Retrieval-document',
    )
    query_vector = model.encode(
        'Lyndeboro accent ottoman furniture',
        prompt_name='Retrieval-query',
    )

    doc_dim = len(document_vector)
    query_dim = len(query_vector)
    print(f'Document embedding dim: {doc_dim}')
    print(f'Query embedding dim: {query_dim}')

    if doc_dim != EMBEDDING_DIMENSIONS or query_dim != EMBEDDING_DIMENSIONS:
        print('FAIL: unexpected embedding dimensions')
        return 1

    print('PASS: EmbeddingGemma loads locally and returns 768-dim vectors')
    return 0


if __name__ == '__main__':
    sys.exit(main())
