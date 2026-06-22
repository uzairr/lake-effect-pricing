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
# Edit .env with your PostgreSQL password and Scrapfly API key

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

## Health check

With the dev server running: `http://127.0.0.1:8000/health/`

## Admin

`http://127.0.0.1:8000/admin/`
