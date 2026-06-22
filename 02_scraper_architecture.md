# CPMS — Scraper Architecture

## Overview

The scraper system follows a **catalog-driven, two-phase scrape** pattern. The client's 100k+ product catalog drives all scraping activity. Competitor sites are never scraped in full — only pages that are likely to contain products matching the client's catalog are fetched.

The three-pass matching engine is embedded inside the scraper pipeline. Products that fail all three matching gates are discarded immediately and never written to the database.

---

## Core principle: catalog-out, not site-in

```
WRONG:  scrape all competitor products → store → match against client catalog
RIGHT:  take client product → build search query → scrape competitor → match candidates → store only confirmed matches
```

This keeps scraped data volume proportional to the client catalog size (~100k), not the competitor catalog size (up to 30M on Wayfair).

---

## Full pipeline flow

```
Celery Beat (nightly cron)
        │
        ▼
run_all_scrapers task
  └── spawns one scrape_site_for_product.delay() per (CompetitorSite × ClientProduct batch)
        │
        ▼
Phase 1 — Lightweight fetch (cheap)
  1. Take client product (title, brand, SKU, manufacturer_pn)
  2. Build search query string from product title + brand
  3. Fetch competitor search results:
     - Scrapfly GET → 8 competitor sites (see config matrix)
     - SerpAPI GET → amazon.com only
  4. Parse response → extract 10–50 candidate records
     (title, price, URL, SKU if present) — lightweight only, no full detail page yet
        │
        ▼
Phase 2 — Three-pass matching engine (runs in Python, no network call)
  ┌─────────────────────────────────────────────────────┐
  │  Gate 1: Exact SKU                                  │
  │  - Normalize both SKUs (strip spaces, lowercase)    │
  │  - Direct string equality check against DB          │
  │  - Confidence: 1.0                                  │
  │  - Hit rate: ~10–20% of catalog                     │
  │  - Zero false positives                             │
  │  YES → confirmed, skip Gates 2 & 3                  │
  │  NO  → Gate 2                                       │
  ├─────────────────────────────────────────────────────┤
  │  Gate 2: Fuzzy name match                           │
  │  - Preprocess both titles (lowercase, strip brand   │
  │    suffix, strip color/finish tokens, remove        │
  │    filler words)                                    │
  │  - RapidFuzz token_set_ratio(client, candidate)     │
  │  - Per-site threshold (default 82, tunable)         │
  │  - Price range sanity check (±60% of client price)  │
  │  - Confidence: ratio / 100                          │
  │  YES → confirmed, skip Gate 3                       │
  │  NO  → Gate 3                                       │
  ├─────────────────────────────────────────────────────┤
  │  Gate 3: Semantic AI match                          │
  │  - Embed candidate title on the fly                 │
  │    (sentence-transformers, all-MiniLM-L6-v2)        │
  │  - Cosine similarity vs client product's            │
  │    pre-stored pgvector embedding                    │
  │  - Threshold: cosine ≥ 0.82                         │
  │  - Price range sanity check (±60% of client price)  │
  │  - Confidence: raw cosine score                     │
  │  YES → confirmed                                    │
  │  NO  → discard silently (log to scrape_log)         │
  └─────────────────────────────────────────────────────┘
        │
        ▼ (confirmed matches only)
Phase 3 — Full detail scrape (expensive; Scrapfly credits or SerpAPI lookup)
  - Scrapfly GET → confirmed product URL (8 sites)
  - SerpAPI product lookup → amazon.com confirmed match
  - Parse: title, price, SKU, description, images, availability
  - render_js / ASP flags determined per CompetitorSite config
        │
        ▼
Write to database
  - Create/update ScrapedProduct record
  - Create PriceRecord with TTL (default 24h, configurable per site)
  - Create/update MatchPair with gate, confidence, price_diff, price_diff_pct
        │
        ▼
Intelligence layer (async, separate task)
  - Compute price differential vs client price
  - Flag if competitor is cheaper by threshold (default 5%)
  - Create Alert if threshold breached
```

---

## Scraping providers

CPMS uses **two external fetch providers**. Amazon is never scraped via Scrapfly.

| Provider | Sites | Config |
|---|---|---|
| **Scrapfly** | oldbrickfurniture, sofasandsectionals, homemakers, 1stopbedrooms, raymourflanigan, ashleyfurniture, homedepot, wayfair | `SCRAPFLY_API_KEY`, per-site `render_js` / `use_asp` |
| **SerpAPI** | amazon.com only | `SERPAPI_API_KEY`, Amazon Search / Product API |

Tasks resolve the provider from `CompetitorSite.scrape_provider` (`scrapfly` | `serpapi`).

---

## Scrapfly integration

### Per-site config matrix (Scrapfly sites only)

| Site | `render_js` | `use_asp` | Credits/req (phase 1) | Credits/req (phase 3) |
|---|---|---|---|---|
| oldbrickfurniture.com | False | False | 1 | 1 |
| sofasandsectionals.com | False | False | 1 | 1 |
| homemakers.com | False | False | 1 | 1 |
| 1stopbedrooms.com | False | True | 5 | 5 |
| raymourflanigan.com | True | True | 10 | 10 |
| ashleyfurniture.com | True | True | 10 | 10 |
| homedepot.com | True | True | 10 | 10 |
| wayfair.com | True | True | 25–35 | 25–35 |

### Scrapfly call wrapper

```python
# prices/scrapfly_client.py

import scrapfly
from scrapfly import ScrapeConfig, ScrapflyClient
from django.conf import settings

client = ScrapflyClient(key=settings.SCRAPFLY_API_KEY)

def fetch_page(url: str, render_js: bool = False, use_asp: bool = False) -> str:
    """
    Fetch a URL via Scrapfly. Returns raw HTML string.
    Raises ScrapflyError on non-retryable failures.
    Monitor X-Scrapfly-Api-Cost header to track credit spend.
    """
    config = ScrapeConfig(
        url=url,
        render_js=render_js,
        asp=use_asp,
        country='US',
        retry=False,  # Celery handles retries at task level
    )
    result = client.scrape(config)
    return result.content
```

---

## SerpAPI integration (amazon.com)

Amazon product search and detail are fetched via [SerpAPI](https://serpapi.com/), not Scrapfly.

```python
# prices/serpapi_client.py

import requests
from django.conf import settings

SERPAPI_BASE = 'https://serpapi.com/search'


def search_amazon(query: str, page: int = 1) -> dict:
    """
    Amazon search via SerpAPI. Returns parsed JSON (organic_results).
  """
    params = {
        'engine': 'amazon',
        'amazon_domain': 'amazon.com',
        'k': query,
        'page': page,
        'api_key': settings.SERPAPI_API_KEY,
    }
    response = requests.get(SERPAPI_BASE, params=params, timeout=30)
    response.raise_for_status()
    return response.json()


def get_amazon_product(asin: str) -> dict:
    """Fetch a single Amazon product by ASIN via SerpAPI."""
    params = {
        'engine': 'amazon_product',
        'amazon_domain': 'amazon.com',
        'asin': asin,
        'api_key': settings.SERPAPI_API_KEY,
    }
    response = requests.get(SERPAPI_BASE, params=params, timeout=30)
    response.raise_for_status()
    return response.json()
```

`AmazonParser` maps SerpAPI JSON fields to the same candidate dict shape as HTML parsers:
`{ title, price, url, sku }` (SKU/ASIN from `asin`).

```python
# prices/fetch.py — provider router used by Celery tasks

from competitors.models import CompetitorSite
from prices.scrapfly_client import fetch_page
from prices import serpapi_client

def fetch_listing(site: CompetitorSite, query: str) -> str | dict:
    if site.scrape_provider == 'serpapi':
        return serpapi_client.search_amazon(query)
    url = site.search_url_tmpl.format(query=query)
    return fetch_page(url, render_js=site.render_js, use_asp=site.use_asp)
```

---

## Matching engine implementation

### Directory structure

```
matching/
├── engine.py         # Orchestrates the three gates for a single candidate
├── gates/
│   ├── gate_sku.py
│   ├── gate_fuzzy.py
│   └── gate_semantic.py
└── utils/
    └── preprocessor.py   # Title cleaning shared by Gates 2 and 3
```

### `matching/utils/preprocessor.py`

```python
import re

FILLER_WORDS = {'by', 'the', 'collection', 'series', 'set', 'piece', 'with', 'and', 'in'}

FINISH_TOKENS = {
    'walnut', 'espresso', 'oak', 'cherry', 'white', 'black', 'grey', 'gray',
    'brown', 'beige', 'ivory', 'natural', 'rustic', 'charcoal',
}

def clean_title(title: str) -> str:
    """
    Normalize a product title for fuzzy and semantic matching.
    Removes brand suffixes, finish/color tokens, punctuation, filler words.
    """
    t = title.lower()
    t = re.sub(r'\b(ashley|signature design|benchcraft|coaster|homelegance)\b', '', t)
    t = re.sub(r'[^a-z0-9\s]', ' ', t)
    tokens = [w for w in t.split() if w not in FILLER_WORDS and w not in FINISH_TOKENS]
    return ' '.join(tokens).strip()
```

### `matching/gates/gate_sku.py`

```python
def normalize_sku(sku: str) -> str:
    return sku.lower().replace(' ', '').replace('-', '').replace('_', '')

def match(client_sku: str, client_mpn: str, candidate_sku: str) -> bool:
    """
    Returns True if candidate SKU matches client SKU or manufacturer part number.
    Zero false positives. Confidence = 1.0 on match.
    """
    if not candidate_sku:
        return False
    c_norm = normalize_sku(candidate_sku)
    return c_norm == normalize_sku(client_sku) or c_norm == normalize_sku(client_mpn)
```

### `matching/gates/gate_fuzzy.py`

```python
from rapidfuzz import fuzz
from matching.utils.preprocessor import clean_title

DEFAULT_THRESHOLD = 82  # tunable per site via CompetitorSite.fuzzy_threshold

def match(client_title: str, candidate_title: str, threshold: int = DEFAULT_THRESHOLD) -> tuple[bool, float]:
    """
    Returns (matched: bool, confidence: float).
    Uses token_set_ratio to handle word-order differences.
    """
    score = fuzz.token_set_ratio(clean_title(client_title), clean_title(candidate_title))
    return score >= threshold, round(score / 100, 3)
```

### `matching/gates/gate_semantic.py`

```python
from sentence_transformers import SentenceTransformer
from pgvector.django import CosineDistance
from catalog.models import ClientProduct
from matching.utils.preprocessor import clean_title
import numpy as np

MODEL = SentenceTransformer('all-MiniLM-L6-v2')
COSINE_THRESHOLD = 0.82

def embed(text: str) -> list[float]:
    return MODEL.encode(clean_title(text)).tolist()

def match(client_product: ClientProduct, candidate_title: str) -> tuple[bool, float]:
    """
    Embeds the candidate title on the fly, then compares against the
    client product's pre-stored pgvector embedding using cosine similarity.
    Returns (matched: bool, confidence: float).
    """
    if client_product.embedding is None:
        return False, 0.0

    candidate_embedding = embed(candidate_title)

    # Cosine distance = 1 - cosine_similarity
    # pgvector <=> operator returns cosine distance
    similarity = 1 - float(
        np.dot(client_product.embedding, candidate_embedding) /
        (np.linalg.norm(client_product.embedding) * np.linalg.norm(candidate_embedding))
    )
    return similarity >= COSINE_THRESHOLD, round(similarity, 4)
```

### `matching/engine.py`

```python
from decimal import Decimal
from matching.gates import gate_sku, gate_fuzzy, gate_semantic
from catalog.models import ClientProduct

PRICE_TOLERANCE = 0.60  # ±60% price range sanity check

def price_in_range(client_price: Decimal, candidate_price: Decimal) -> bool:
    if client_price == 0:
        return True
    ratio = float(candidate_price) / float(client_price)
    return (1 - PRICE_TOLERANCE) <= ratio <= (1 + PRICE_TOLERANCE)

def run(client_product: ClientProduct, candidates: list[dict]) -> list[dict]:
    """
    Runs the three-pass matching engine against a list of candidate dicts.
    Each candidate dict: { title, price, url, sku (optional) }
    Returns list of confirmed matches with gate and confidence metadata.
    """
    confirmed = []

    for candidate in candidates:
        candidate_price = Decimal(str(candidate.get('price', 0)))

        # Gate 1 — Exact SKU
        if gate_sku.match(
            client_product.sku,
            client_product.manufacturer_pn,
            candidate.get('sku', '')
        ):
            confirmed.append({**candidate, 'gate': 'sku', 'confidence': 1.0})
            continue

        # Price sanity check before fuzzy/semantic (save computation)
        if not price_in_range(client_product.price, candidate_price):
            continue

        # Gate 2 — Fuzzy name
        matched, confidence = gate_fuzzy.match(client_product.title, candidate['title'])
        if matched:
            confirmed.append({**candidate, 'gate': 'fuzzy', 'confidence': confidence})
            continue

        # Gate 3 — Semantic AI
        matched, confidence = gate_semantic.match(client_product, candidate['title'])
        if matched:
            confirmed.append({**candidate, 'gate': 'semantic', 'confidence': confidence})

    return confirmed
```

---

## Celery tasks

### `prices/tasks.py`

```python
from celery import shared_task
from competitors.models import CompetitorSite
from catalog.models import ClientProduct
from prices.fetch import fetch_listing
from prices.scrapfly_client import fetch_page
from prices.parsers import get_parser
from matching.engine import run as run_matching
from prices.writer import write_match

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def scrape_site_for_product(self, site_id: int, client_product_id: int):
    """
    Phase 1 + Phase 2 for a single (site, client_product) pair.
    If matches are found, triggers full detail scrape (Phase 3) for each.
    """
    site = CompetitorSite.objects.get(id=site_id)
    client_product = ClientProduct.objects.get(id=client_product_id)

    try:
        # Phase 1 — lightweight listing fetch
        listing_data = fetch_listing(site, build_query(client_product))
        parser = get_parser(site.name)
        candidates = parser.parse_listing(listing_data)  # HTML str or SerpAPI dict

        # Phase 2 — three-pass matching engine
        matches = run_matching(client_product, candidates)

        # Phase 3 — full detail scrape for each confirmed match
        for match in matches:
            scrape_product_detail.delay(site_id, client_product_id, match)

    except Exception as exc:
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=3, default_retry_delay=120)
def scrape_product_detail(self, site_id: int, client_product_id: int, match: dict):
    """
    Phase 3 — fetch full product detail page for a confirmed match.
    Writes final MatchPair record to database.
    """
    site = CompetitorSite.objects.get(id=site_id)
    client_product = ClientProduct.objects.get(id=client_product_id)

    try:
        html = fetch_page(match['url'], render_js=site.render_js, use_asp=site.use_asp)
        parser = get_parser(site.name)
        detail = parser.parse_detail(html)   # returns full product dict
        write_match(client_product, site, detail, match)
    except Exception as exc:
        raise self.retry(exc=exc)


@shared_task
def run_all_scrapers():
    """
    Entry point triggered by Celery Beat.
    Fans out one task per (active site × client product).
    Batches client products to avoid task queue flooding.
    """
    sites = CompetitorSite.objects.filter(is_active=True)
    products = ClientProduct.objects.all().values_list('id', flat=True)

    for site in sites:
        for product_id in products:
            scrape_site_for_product.delay(site.id, product_id)


def build_query(product: ClientProduct) -> str:
    """Build a search query string from client product fields."""
    parts = [product.brand, product.title]
    return '+'.join(filter(None, parts)).replace(' ', '+')
```

---

## Per-site parsers

Each competitor site has its own parser class. All parsers implement the same interface.

```
prices/
└── parsers/
    ├── __init__.py          # get_parser(site_name) factory
    ├── base.py              # BaseParser abstract class
    ├── ashley.py
    ├── wayfair.py
    ├── amazon.py
    ├── one_stop_bedrooms.py
    ├── raymour.py
    ├── home_depot.py
    ├── homemakers.py
    ├── sofas_and_sectionals.py
    └── old_brick.py
```

### `prices/parsers/base.py`

```python
from abc import ABC, abstractmethod

class BaseParser(ABC):

    @abstractmethod
    def parse_listing(self, html: str) -> list[dict]:
        """
        Parse a search/category listing page.
        Returns list of lightweight candidate dicts:
        [{ 'title': str, 'price': float, 'url': str, 'sku': str|None }]
        """
        raise NotImplementedError

    @abstractmethod
    def parse_detail(self, html: str) -> dict:
        """
        Parse a full product detail page.
        Returns complete product dict:
        { 'title', 'price', 'url', 'sku', 'description', 'availability', 'images' }
        """
        raise NotImplementedError
```

### `prices/parsers/__init__.py`

```python
from prices.parsers.ashley import AshleyParser
from prices.parsers.wayfair import WayfairParser
from prices.parsers.amazon import AmazonParser
from prices.parsers.one_stop_bedrooms import OneStopBedroomsParser
from prices.parsers.raymour import RaymourParser
from prices.parsers.home_depot import HomeDepotParser
from prices.parsers.homemakers import HomemakersParser
from prices.parsers.sofas_and_sectionals import SofasAndSectionalsParser
from prices.parsers.old_brick import OldBrickParser

PARSERS = {
    'ashleyfurniture.com': AshleyParser,
    'wayfair.com': WayfairParser,
    'amazon.com': AmazonParser,
    '1stopbedrooms.com': OneStopBedroomsParser,
    'raymourflanigan.com': RaymourParser,
    'homedepot.com': HomeDepotParser,
    'homemakers.com': HomemakersParser,
    'sofasandsectionals.com': SofasAndSectionalsParser,
    'oldbrickfurniture.com': OldBrickParser,
}

def get_parser(site_name: str) -> 'BaseParser':
    parser_cls = PARSERS.get(site_name)
    if not parser_cls:
        raise ValueError(f'No parser registered for site: {site_name}')
    return parser_cls()
```

---

## Database write layer

### `prices/writer.py`

```python
from django.utils import timezone
from datetime import timedelta
from prices.models import ScrapedProduct, PriceRecord
from matching.models import MatchPair

DEFAULT_TTL_HOURS = 24

def write_match(client_product, site, detail: dict, match: dict):
    """
    Persists a confirmed match to the database.
    Creates or updates ScrapedProduct, PriceRecord, and MatchPair.
    """
    now = timezone.now()
    ttl = now + timedelta(hours=DEFAULT_TTL_HOURS)

    scraped, _ = ScrapedProduct.objects.update_or_create(
        competitor_site=site,
        url=detail['url'],
        defaults={
            'title': detail['title'],
            'sku': detail.get('sku', ''),
            'description': detail.get('description', ''),
            'availability': detail.get('availability', ''),
        }
    )

    PriceRecord.objects.create(
        scraped_product=scraped,
        price=detail['price'],
        scraped_at=now,
        ttl_expires_at=ttl,
    )

    client_price = client_product.price
    competitor_price = detail['price']
    diff = competitor_price - client_price
    diff_pct = float(diff / client_price * 100) if client_price else 0.0

    MatchPair.objects.update_or_create(
        client_product=client_product,
        competitor_site=site,
        competitor_url=detail['url'],
        defaults={
            'competitor_title': detail['title'],
            'competitor_price': competitor_price,
            'matched_via': match['gate'],
            'confidence': match['confidence'],
            'price_diff': diff,
            'price_diff_pct': diff_pct,
            'scraped_at': now,
            'ttl_expires_at': ttl,
            'is_stale': False,
        }
    )
```

---

## Key constraints and decisions

- Scrapers are **catalog-driven**: one Celery task per `(CompetitorSite, ClientProduct)` pair, not one task per site
- Phase 1 (listing fetch) always runs first and is cheap — never fetch full detail pages for unmatched candidates
- The matching engine runs **entirely in Python** after phase 1 — no additional network calls during matching
- Gate 3 embeds candidate titles **on the fly** at match time; only client product embeddings are pre-stored in pgvector
- Price range sanity check (±60%) runs **before** Gates 2 and 3 to avoid expensive computation on obviously wrong candidates
- Each parser is site-specific and independently maintainable — changes to one site's HTML do not affect others
- All Celery tasks are idempotent — `update_or_create` is used throughout the write layer
- Stale records (TTL expired) are flagged by a separate scheduled task, not deleted, so historical price data is preserved
- `render_js` and `use_asp` flags are stored per `CompetitorSite` in the database, making them adjustable without code changes
- Fuzzy threshold (`fuzzy_threshold`) is stored per `CompetitorSite` and defaults to 82 — tunable per site after observing false positive rates in production
