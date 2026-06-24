# CPMS — Project Setup

## Project overview

Competitive Pricing Analysis System (CPMS) for Lake Effect Furniture & Mattress. The system scrapes competitor furniture websites, matches competitor products against the client's catalog using a three-pass matching engine, and stores price comparison data for dashboard reporting.

**Client:** Lake Effect Furniture & Mattress  
**Django project name:** `pricewatch`  
**Environment:** Local development only (no Docker, no server setup)

---

## Tech stack

| Layer | Technology |
|---|---|
| Backend framework | Django 4.2 + Django REST Framework |
| Database | PostgreSQL 15 + pgvector extension |
| Task queue | Celery 5 + Redis (broker + result backend) |
| Scraping API | Scrapfly (8 competitor sites) + SerpAPI (amazon.com) |
| HTML parsing | BeautifulSoup4 + lxml |
| Fuzzy matching | RapidFuzz |
| Semantic embeddings | sentence-transformers (`google/embeddinggemma-300m`, 768-dim) |
| Vector search | pgvector (cosine similarity via Django ORM) |
| Frontend | React (separate repo, consumes DRF API) |
| Python version | 3.11+ |

---

## Django apps

The `pricewatch` project is split into seven focused apps:

| App | Responsibility |
|---|---|
| `catalog` | Client product catalog — 100k+ products with embeddings stored in pgvector |
| `competitors` | Competitor site registry — URLs, scraper config, credit cost per site |
| `prices` | Raw scraped price records with freshness TTL |
| `matching` | Product matching engine — match pairs, confidence scores, gate history |
| `intelligence` | Aggregated price intelligence — diffs, alerts, trends |
| `dashboard` | DRF API endpoints consumed by the React frontend |
| `accounts` | User auth (token-based) |

---

## Project directory structure

```
pricewatch/
├── manage.py
├── requirements.txt
├── .env
├── pricewatch/
│   ├── settings/
│   │   ├── base.py
│   │   ├── local.py
│   │   └── production.py
│   ├── urls.py
│   ├── celery.py
│   └── wsgi.py
├── catalog/
│   ├── models.py          # ClientProduct, ProductEmbedding
│   ├── admin.py
│   ├── serializers.py
│   └── management/
│       └── commands/
│           └── import_catalog.py
├── competitors/
│   ├── models.py          # CompetitorSite, ScrapeConfig
│   └── admin.py
├── prices/
│   ├── models.py          # ScrapedProduct, PriceRecord
│   └── tasks.py           # Celery scrape tasks
├── matching/
│   ├── models.py          # MatchPair, MatchHistory
│   ├── engine.py          # Three-pass matching logic
│   └── gates/
│       ├── gate_sku.py
│       ├── gate_fuzzy.py
│       └── gate_semantic.py
├── intelligence/
│   ├── models.py          # PriceDiff, Alert
│   └── analyzers.py
├── dashboard/
│   ├── views.py
│   ├── serializers.py
│   └── urls.py
└── accounts/
    ├── models.py
    └── views.py
```

---

## Environment variables (`.env`)

```env
# Django
DJANGO_SETTINGS_MODULE=pricewatch.settings.local
SECRET_KEY=your-secret-key-here
DEBUG=True

# PostgreSQL
DB_NAME=pricewatch_db
DB_USER=postgres
DB_PASSWORD=postgres
DB_HOST=localhost
DB_PORT=5432

# Redis
REDIS_URL=redis://localhost:6379/0

# Scrapfly (8 competitor sites — not Amazon)
SCRAPFLY_API_KEY=your-scrapfly-api-key-here

# SerpAPI (amazon.com only)
SERPAPI_API_KEY=your-serpapi-api-key-here

# Hugging Face (EmbeddingGemma — accept Gemma license on HF before first download)
HF_TOKEN=your-huggingface-token-here

# Celery
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/1
```

---

## Core dependencies (`requirements.txt`)

```txt
# Django
django==4.2.*
djangorestframework==3.15.*
django-environ==0.11.*
django-extensions==3.2.*

# Database
psycopg2-binary==2.9.*
pgvector==0.2.*

# Celery
celery==5.3.*
redis==5.0.*
django-celery-beat==2.6.*
django-celery-results==2.5.*

# Scraping
scrapfly-sdk==0.8.*
beautifulsoup4==4.12.*
lxml==5.1.*

# Matching
rapidfuzz==3.6.*
sentence-transformers==2.7.*
torch==2.2.*
numpy==1.26.*

# Utilities
python-dotenv==1.0.*
requests==2.31.*
```

---

## PostgreSQL + pgvector setup

```sql
-- Run once after creating the database
CREATE EXTENSION IF NOT EXISTS vector;
```

Django settings database block:

```python
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': env('DB_NAME'),
        'USER': env('DB_USER'),
        'PASSWORD': env('DB_PASSWORD'),
        'HOST': env('DB_HOST', default='localhost'),
        'PORT': env('DB_PORT', default='5432'),
    }
}
```

---

## Core models (summary)

### `catalog.ClientProduct`

```python
from pgvector.django import VectorField

class ClientProduct(models.Model):
    sku             = models.CharField(max_length=100, unique=True)
    manufacturer_pn = models.CharField(max_length=100, blank=True)
    title           = models.CharField(max_length=500)
    brand           = models.CharField(max_length=200)
    category        = models.CharField(max_length=200)
    price           = models.DecimalField(max_digits=10, decimal_places=2)
    embedding       = VectorField(dimensions=768, null=True)  # EmbeddingGemma output
    created_at      = models.DateTimeField(auto_now_add=True)
    updated_at      = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=['sku']),
            models.Index(fields=['manufacturer_pn']),
        ]
```

### `competitors.CompetitorSite`

```python
class CompetitorSite(models.Model):
    SCRAPE_PROVIDER_CHOICES = [
        ('scrapfly', 'Scrapfly'),
        ('serpapi', 'SerpAPI'),
    ]

    name            = models.CharField(max_length=200)
    base_url        = models.URLField()
    search_url_tmpl = models.CharField(max_length=500)  # Scrapfly sites only; unused for SerpAPI
    scrape_provider = models.CharField(max_length=20, choices=SCRAPE_PROVIDER_CHOICES, default='scrapfly')
    render_js       = models.BooleanField(default=False)
    use_asp         = models.BooleanField(default=False)   # Scrapfly anti-scraping protection
    credits_per_req = models.IntegerField(default=1)
    is_active       = models.BooleanField(default=True)
```

### `matching.MatchPair`

```python
class MatchPair(models.Model):
    GATE_CHOICES = [('sku', 'SKU'), ('fuzzy', 'Fuzzy'), ('semantic', 'Semantic')]

    client_product    = models.ForeignKey('catalog.ClientProduct', on_delete=models.CASCADE)
    competitor_site   = models.ForeignKey('competitors.CompetitorSite', on_delete=models.CASCADE)
    competitor_url    = models.URLField()
    competitor_title  = models.CharField(max_length=500)
    competitor_price  = models.DecimalField(max_digits=10, decimal_places=2)
    matched_via       = models.CharField(max_length=20, choices=GATE_CHOICES)
    confidence        = models.FloatField()              # 1.0 (SKU) | 0.6–0.9 (fuzzy) | variable (semantic)
    price_diff        = models.DecimalField(max_digits=10, decimal_places=2)
    price_diff_pct    = models.FloatField()
    scraped_at        = models.DateTimeField()
    ttl_expires_at    = models.DateTimeField()           # freshness expiry
    is_stale          = models.BooleanField(default=False)
```

---

## Celery setup (`pricewatch/celery.py`)

```python
import os
from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pricewatch.settings.local')

app = Celery('pricewatch')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()
```

Celery Beat schedule (in `settings/base.py`):

```python
from celery.schedules import crontab

CELERY_BEAT_SCHEDULE = {
    'scrape-all-competitors': {
        'task': 'prices.tasks.run_all_scrapers',
        'schedule': crontab(hour=2, minute=0),  # nightly at 2am
    },
}
```

---

## Local development commands

```bash
# 1. Create and activate virtual environment
python -m venv venv
source venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Create PostgreSQL database
createdb pricewatch_db

# 4. Enable pgvector
psql pricewatch_db -c "CREATE EXTENSION IF NOT EXISTS vector;"

# 5. Run migrations
python manage.py migrate

# 6. Create superuser
python manage.py createsuperuser

# 7. Start Redis (required for Celery)
redis-server

# 8. Start Celery worker (separate terminal)
celery -A pricewatch worker --loglevel=info

# 9. Start Celery Beat scheduler (separate terminal)
celery -A pricewatch beat --loglevel=info --scheduler django_celery_beat.schedulers:DatabaseScheduler

# 10. Start Django dev server
python manage.py runserver
```

---

## Key constraints and decisions

- No Docker in local development — all services run natively
- No server/deployment config in scope
- Scrapfly for 8 competitor sites; SerpAPI for amazon.com — no Playwright, Selenium, or local browsers
- `render_js=False` by default on Scrapfly calls; enabled per-site only when needed
- pgvector embedding dimensions fixed at 768 (matches `google/embeddinggemma-300m`)
- Embeddings are pre-generated at catalog import time, not at query time
- All Celery tasks are idempotent — safe to retry on failure
- Match confidence is always persisted alongside the matched pair for dashboard transparency
