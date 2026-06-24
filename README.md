# CPMS — Competitive Pricing Analysis System

Django backend for Lake Effect Furniture & Mattress competitive price monitoring.

## Prerequisites

- Python 3.12+
- PostgreSQL 15+ with [pgvector](https://github.com/pgvector/pgvector) extension
- Redis (for Celery broker and result backend)

## Quick start (Windows)

```powershell
# 1. Virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Environment
copy .env.example .env
# Edit .env: PostgreSQL credentials, Scrapfly/SerpAPI keys, and HF_TOKEN
# Accept the Gemma license at https://huggingface.co/google/embeddinggemma-300m before first embed

# 4. Create database and enable pgvector
psql -U postgres -c "CREATE DATABASE pricewatch_db;"
psql -U postgres -d pricewatch_db -c "CREATE EXTENSION IF NOT EXISTS vector;"

# 5. Migrations
python manage.py migrate

# 6. Superuser (optional)
python manage.py createsuperuser

# 7. Run services (separate terminals)
redis-server
celery -A pricewatch worker --loglevel=info
celery -A pricewatch beat --loglevel=info --scheduler django_celery_beat.schedulers:DatabaseScheduler
python manage.py runserver
```

## Project structure

| App | Purpose |
|---|---|
| `catalog` | Client product catalog with pgvector embeddings |
| `competitors` | Competitor site registry and scrape config |
| `prices` | Scraped products and price records |
| `matching` | Three-pass matching engine (SKU → fuzzy → semantic) |
| `intelligence` | Price diffs and alerts |
| `dashboard` | Health check and future API endpoints |
| `accounts` | Auth placeholder (Django default User) |

## Embeddings

Catalog semantic matching uses **EmbeddingGemma** (`google/embeddinggemma-300m`, 768-dim vectors) via local Sentence Transformers.

```powershell
# After migrate — embed pilot SKUs first, then full catalog
python manage.py generate_embeddings --pilot-only --force
python manage.py generate_embeddings --force

# Verify environment (includes EmbeddingGemma smoke test)
python scripts/phase0_check.py
```

## Health check

With the dev server running: `http://127.0.0.1:8000/health/`

## Admin

`http://127.0.0.1:8000/admin/`
