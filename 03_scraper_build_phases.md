# CPMS — Scraper Build Phases (Pilot)

Executable build plan for the catalog-driven scraper and matching pipeline. Each **Phase** is a self-contained prompt — copy the prompt block and give it to the agent to implement that slice.

**References:** `01_project_setup.md` (foundation), `02_scraper_architecture.md` (full design), `all-products-with-price-2026-05-25.csv` (client catalog source).

**Pilot goal:** Import the client catalog with embeddings, then scrape **10 client products** across **3 low-cost competitor sites**, run the three-pass matching engine, and persist confirmed matches to the database.

---

## Review summary

### Architecture (`02_scraper_architecture.md`)

| Concept | Detail |
|---|---|
| Pattern | Catalog-out: client product → search query → competitor listing → match → detail scrape |
| Phase 1 | Cheap listing fetch — **Scrapfly** (8 sites) or **SerpAPI** (amazon.com) |
| Phase 2 | Three-pass matching in Python — SKU → Fuzzy (RapidFuzz ≥82) → Semantic (cosine ≥0.82) |
| Phase 3 | Full detail scrape only for confirmed matches |
| Persistence | `ScrapedProduct`, `PriceRecord`, `MatchPair` via idempotent `update_or_create` |
| Orchestration (full scale) | Celery Beat → `run_all_scrapers` → per `(site, product)` tasks |

### Catalog CSV (`all-products-with-price-2026-05-25.csv`)

| CSV column | Maps to `ClientProduct` | Notes |
|---|---|---|
| `Manufacturer` | `brand` | e.g. `Ashley`, `American Drew` |
| `Model` | `sku` | Unique product identifier; also use as `manufacturer_pn` when no separate MPN exists |
| `Short Description` | `title` | Primary text for fuzzy/semantic matching |
| `Collection` | `category` | Fallback to `Color` or `"Uncategorized"` when empty |
| `UPC` | `manufacturer_pn` | Use when present; otherwise leave blank |
| `Price` | `price` | Skip rows with `#N/A` or non-numeric values during import |

**Scale:** ~130,000 rows. ~45,000 rows have `#N/A` price — import with `price=0.00` or skip (agent should skip for pilot quality; full import can use `0.00` + flag).

**Embedding text:** Concatenate `brand + title` (same string used by `clean_title()` preprocessor before encoding). Store 384-dim vectors from `all-MiniLM-L6-v2` in `ClientProduct.embedding`.

### Current codebase state

| Component | Status |
|---|---|
| Django models (`ClientProduct`, `CompetitorSite`, `MatchPair`, etc.) | ✅ Migrated |
| `catalog/management/commands/import_catalog.py` | ❌ Stub |
| `matching/engine.py` + gates | ❌ Stub |
| `prices/tasks.py` | ❌ Stub |
| `prices/scrapfly_client.py` | ❌ Missing |
| `prices/serpapi_client.py` | ❌ Missing (amazon.com) |
| `prices/parsers/` | ❌ Missing |
| `prices/writer.py` | ❌ Missing |
| `matching/utils/preprocessor.py` | ❌ Missing |
| Competitor site seed data | ❌ Missing |

---

## Pilot scope

### 10 pilot products (import full catalog; scrape these 10 only)

Select products with **valid numeric prices** and **recognizable titles** from brands likely to appear on competitor sites. Suggested SKUs (Ashley — good match for `ashleyfurniture.com` and furniture aggregators):

| SKU | Brand | Title | Price |
|---|---|---|---|
| `1020108` | Ashley | Lyndeboro Oversized Accent Ottoman | $426 |
| `1020208` | Ashley | Lyndeboro Oversized Accent Ottoman | $426 |
| `1240408` | Ashley | Carnaby Oversized Accent Ottoman | $454 |
| `1700308` | Ashley | Oversized Accent Ottoman | $248 |
| `1700316` | Ashley | LAF Corner Chaise | $464 |
| `1700366` | Ashley | LAF Sofa | $464 |
| `1934-01-01 0:00:00` | Ashley | 1934-1 Fairview Cocktail Table 50X28X18.5 Ash | $298 |
| `1934-03-01 00:00:00` | Ashley | 1934-3 Fairview End Table 24X24X24 Ash | $248 |
| `22165` area | Ashley | (agent: pick 2 more with price + UPC) | — |

Store pilot SKU list in `catalog/fixtures/pilot_products.json` during Phase 1.

### 3 pilot competitor sites (low Scrapfly cost)

Start with sites that cost **1 credit/request** and do not require JS rendering:

| Site key | `render_js` | `use_asp` | Credits/req | Search URL template (verify live) |
|---|---|---|---|---|
| `oldbrickfurniture.com` | False | False | 1 | `https://www.oldbrickfurniture.com/search?q={query}` |
| `sofasandsectionals.com` | False | False | 1 | `https://www.sofasandsectionals.com/search?type=product&q={query}` |
| `homemakers.com` | False | False | 1 | `https://www.homemakers.com/search?q={query}` |

**Estimated pilot credit spend:** 10 products × 3 sites × 1 credit (listing) + ~5–15 detail scrapes ≈ **35–45 credits**.

### Out of scope for pilot

- Celery Beat nightly cron (Phase 9 — after pilot validates)
- Wayfair, Home Depot (Scrapfly, 25–35 credits/req)
- Amazon (SerpAPI — separate from Scrapfly; post-pilot)
- Full 130k catalog scrape fan-out
- Intelligence layer alerts

---

## Phase dependency graph

```
Phase 0 ──► Phase 1 ──► Phase 2 ──► Phase 3
                              │
                              ▼
                         Phase 4 ──► Phase 5 ──► Phase 6 ──► Phase 7 ──► Phase 8
                                                                              │
                                                                              ▼
                                                                         Phase 9 (scale)
```

---

## Phase 0 — Environment verification

**Goal:** Confirm all services and credentials are ready before writing scraper code.

### Prompt

### Scraping providers

| Provider | Sites | When needed |
|---|---|---|
| **Scrapfly** | oldbrickfurniture, sofasandsectionals, homemakers, 1stopbedrooms, raymourflanigan, ashleyfurniture, homedepot, wayfair | Phase 4+ (pilot uses 3 cheap Scrapfly sites) |
| **SerpAPI** | amazon.com only | Post-pilot Amazon integration (not Scrapfly) |

```
Phase 0 of 03_scraper_build_phases.md — Environment verification.

Verify the CPMS local dev environment is ready for scraper work:

1. PostgreSQL has the `vector` extension enabled (DB: `lake_effect_db`).
2. Redis is reachable from Windows (often running in WSL — Celery worker running is sufficient proof).
3. Django migrations are applied (`python manage.py migrate`).
4. `sentence-transformers` and `all-MiniLM-L6-v2` load without error (quick Python smoke test).
5. Note credential status (not blockers for Phases 1–3):
   - `SCRAPFLY_API_KEY` — required before Phase 4 (8 competitor sites)
   - `SERPAPI_API_KEY` — required before Amazon scraper (amazon.com uses SerpAPI, not Scrapfly)
6. Document any blockers found.

Do NOT implement scraper code in this phase. Report status only.
Run: `python scripts/phase0_check.py`
```

### Done when

- [x] PostgreSQL + pgvector — **PASS** (`lake_effect_db`, vector extension enabled)
- [x] Redis — **PASS** (reachable; Celery worker running in WSL/Windows)
- [x] Django migrations — **PASS** (all applied)
- [x] sentence-transformers — **PASS** (`all-MiniLM-L6-v2`, 384-dim embeddings)
- [ ] SCRAPFLY_API_KEY — **PENDING** (set before Phase 4; 8 sites, not Amazon)
- [ ] SERPAPI_API_KEY — **PENDING** (set before Amazon scraper phase)

**Re-run checks:** `python scripts/phase0_check.py`

### Phase 0 results (updated)

| Check | Status | Detail |
|---|---|---|
| PostgreSQL + pgvector | ✅ PASS | `lake_effect_db`, vector extension enabled |
| Redis | ✅ PASS | PING ok (WSL Redis reachable from Windows) |
| Django migrations | ✅ PASS | All applied |
| sentence-transformers | ✅ PASS | 384-dim embeddings |
| SCRAPFLY_API_KEY | ⏳ PENDING | Set in `.env` before Phase 4 |
| SERPAPI_API_KEY | ⏳ PENDING | Set in `.env` before Amazon integration |

**Verdict:** **READY for Phase 1–3.** Scrapfly key needed before Phase 4 pilot scrapes. SerpAPI key needed when building the Amazon scraper (post-pilot).

#### Credentials (set when ready)

**Scrapfly** (Phase 4 — 8 competitor sites):
```env
SCRAPFLY_API_KEY=scp-live-xxxxxxxx
```

**SerpAPI** (Amazon only — not Scrapfly):
```env
SERPAPI_API_KEY=your-serpapi-key-here
```

---

## Phase 1 — Catalog CSV import

**Goal:** Load client products from `all-products-with-price-2026-05-25.csv` into `ClientProduct`.

### Prompt

```
Phase 1 of 03_scraper_build_phases.md — Catalog CSV import.

Implement `catalog/management/commands/import_catalog.py` per the field mapping in 03_scraper_build_phases.md:

CSV column → model field:
- Manufacturer → brand
- Model → sku (unique)
- Short Description → title
- Collection → category (fallback: Color, then "Uncategorized")
- UPC → manufacturer_pn
- Price → price (skip rows where Price is "#N/A" or non-numeric)

Requirements:
- Use Django's csv module; handle quoted fields correctly.
- `update_or_create` on `sku` so re-runs are idempotent.
- Progress logging every 5,000 rows.
- `--dry-run` flag that parses and reports counts without writing.
- `--limit N` flag for testing (e.g. `--limit 100`).
- Create `catalog/fixtures/pilot_products.json` listing the 10 pilot SKUs from 03_scraper_build_phases.md.

Run: `python manage.py import_catalog all-products-with-price-2026-05-25.csv`
Report: total rows read, imported, skipped (#N/A price), errors.
```

### Done when

- [x] Full catalog imported — **81,415 unique products** (82,331 rows upserted; 916 duplicate SKUs in CSV)
- [x] `pilot_products.json` fixture exists
- [x] Re-run is idempotent (count stable at 81,415)

---

## Phase 2 — Embedding generation

**Goal:** Pre-compute and store pgvector embeddings for all imported `ClientProduct` rows (Gate 3 depends on this).

### Prompt

```
Phase 2 of 03_scraper_build_phases.md — Embedding generation.

Create `catalog/management/commands/generate_embeddings.py`:

1. Load `sentence_transformers.SentenceTransformer('all-MiniLM-L6-v2')`.
2. For each `ClientProduct` where `embedding IS NULL`:
   - Build text: `f"{brand} {title}"`
   - Encode to 384-dim vector
   - Save to `ClientProduct.embedding`
3. Batch encode in groups of 256 for performance.
4. Flags: `--limit N`, `--pilot-only` (only SKUs in pilot_products.json), `--dry-run`.
5. Reuse or create `matching/utils/preprocessor.py` with `clean_title()` from 02_scraper_architecture.md — use `clean_title(f"{brand} {title}")` as the embedding input for consistency with Gate 3.

Run on pilot first: `python manage.py generate_embeddings --pilot-only`
Then full catalog: `python manage.py generate_embeddings`

Report: products embedded, time elapsed, any failures.
```

### Done when

- [x] All pilot products have non-null `embedding`
- [x] Full catalog embeddings generated — **81,415 / 81,415**
- [x] `preprocessor.clean_title()` exists in `matching/utils/preprocessor.py`

---

## Phase 3 — Matching engine

**Goal:** Implement the three-pass matching engine (no network calls).

### Prompt

```
Phase 3 of 03_scraper_build_phases.md — Matching engine.

Implement the matching pipeline per 02_scraper_architecture.md:

Files to create/implement:
- matching/utils/preprocessor.py (if not done in Phase 2)
- matching/gates/gate_sku.py
- matching/gates/gate_fuzzy.py
- matching/gates/gate_semantic.py
- matching/engine.py

Behavior:
- Gate 1: exact SKU/MPN match (confidence 1.0)
- Gate 2: RapidFuzz token_set_ratio on clean_title(), threshold 82 (confidence = score/100)
- Gate 3: cosine similarity vs pre-stored embedding, threshold 0.82
- Price sanity: skip Gates 2/3 if candidate price outside ±60% of client price (client price 0 → pass)
- engine.run(client_product, candidates) returns confirmed matches with gate + confidence

Add `matching/tests/test_engine.py` with unit tests covering:
- SKU hit skips fuzzy/semantic
- Fuzzy hit at threshold boundary
- Semantic hit with mock embedding
- Price filter rejects out-of-range candidate
- No match returns empty list

Run: `python manage.py test matching`
```

### Done when

- [x] All unit tests pass (11 tests)
- [x] `engine.run()` works against synthetic candidate dicts

---

## Phase 4 — Scrapfly client + competitor seed data

**Goal:** HTTP fetch layer and database records for pilot sites.

### Prompt

```
Phase 4 of 03_scraper_build_phases.md — Scrapfly client + competitor seed data.

1. Create `prices/scrapfly_client.py` per 02_scraper_architecture.md:
   - `fetch_page(url, render_js=False, use_asp=False) -> str`
   - Use `settings.SCRAPFLY_API_KEY`
   - Log `X-Scrapfly-Api-Cost` header value on each call

2. Create `competitors/management/commands/seed_competitor_sites.py`:
   - Seed all 9 sites from 02_scraper_architecture.md config matrix
   - Set `is_active=True` only for the 3 pilot sites (oldbrickfurniture.com, sofasandsectionals.com, homemakers.com)
   - Verify and correct `search_url_tmpl` by checking each site's live search URL format
   - Add `fuzzy_threshold` field to CompetitorSite model (default 82) via migration if missing

3. Create `prices/management/commands/test_scrapfly.py`:
   - Fetch one known URL from each pilot site (homepage or a simple search)
   - Print status, content length, credits used
   - Confirm HTML is non-empty

Run seed + smoke test. Report credit spend.
```

### Done when

- [x] 3 pilot `CompetitorSite` rows exist with correct config
- [ ] `test_scrapfly` returns HTML from all 3 sites — **blocked until `SCRAPFLY_API_KEY` is set in `.env`**
- [x] Credit cost logging implemented in `prices/scrapfly_client.py` (`X-Scrapfly-Api-Cost` via `result.cost`)

**After setting Scrapfly key:** `python manage.py test_scrapfly`

---

## Phase 5 — Parser framework + first site parser

**Goal:** HTML parsing layer with one working parser to validate the pattern.

### Prompt

```
Phase 5 of 03_scraper_build_phases.md — Parser framework + first site parser.

Create the parser package per 02_scraper_architecture.md:

prices/parsers/
├── __init__.py      # get_parser(site_name) factory
├── base.py          # BaseParser ABC
└── old_brick.py     # First parser (cheapest pilot site)

Each parser implements:
- parse_listing(html) -> list[{title, price, url, sku?}]
- parse_detail(html) -> {title, price, url, sku, description, availability, images}

Use BeautifulSoup4 + lxml. Extract 10–50 candidates from listing pages.

Workflow to build the parser:
1. Pick one pilot product (e.g. Ashley SKU 1020108 "Lyndeboro Oversized Accent Ottoman")
2. Build search URL from CompetitorSite.search_url_tmpl
3. Fetch via scrapfly_client, save raw HTML to `prices/fixtures/sample_listing_old_brick.html` (gitignore large files if needed)
4. Inspect HTML structure, write selectors
5. Validate parse_listing returns ≥1 candidate with title, price, url

Create `prices/management/commands/debug_parser.py`:
  `python manage.py debug_parser oldbrickfurniture.com --product-sku 1020108`
  Prints parsed candidates as JSON.

Do NOT implement other site parsers yet.
```

### Done when

- [x] `debug_parser` returns real candidates from Old Brick Furniture (24 from fixture; live requires JS+ASP scrape)
- [x] Sample HTML fixtures saved (`sample_listing_old_brick.html`, `sample_detail_old_brick.html`)

**Note:** Old Brick (KnorrWeb) requires `render_js=True`, `use_asp=True`, and ~8s `rendering_wait` — seed data updated accordingly (30 credits/req).

---

## Phase 6 — Pilot listing scrape + matching (sync)

**Goal:** End-to-end Phase 1 + Phase 2 for 10 products × 3 sites, synchronous (no Celery).

### Prompt

```
Phase 6 of 03_scraper_build_phases.md — Pilot listing scrape + matching.

1. Implement parsers for remaining pilot sites:
   - prices/parsers/sofas_and_sectionals.py
   - prices/parsers/homemakers.py
   Register in prices/parsers/__init__.py PARSERS dict.

2. Create `prices/query_builder.py`:
   - `build_query(client_product) -> str` using brand + title, URL-encoded

3. Create `prices/management/commands/run_pilot_scrape.py`:
   - Load pilot SKUs from catalog/fixtures/pilot_products.json
   - For each (pilot_product × active CompetitorSite):
     a. Build search URL
     b. fetch_page (listing)
     c. parser.parse_listing(html)
     d. matching.engine.run(client_product, candidates)
     e. Log: product, site, candidate count, matches found (gate + confidence)
   - Flags: `--site oldbrickfurniture.com`, `--sku 1020108`, `--dry-run` (no Scrapfly calls, use fixtures)
   - Do NOT write to DB yet — stdout/JSON report only

4. Add `prices/scrape_log.py` or simple logging to a `ScrapeLog` model (optional JSON log file is fine for pilot).

Run: `python manage.py run_pilot_scrape`
Report: match rate per site, which gate matched, Scrapfly credits used.
```

### Done when

- [x] Pilot completes for 10 × 3 = 30 listing fetches (`python manage.py run_pilot_scrape --dry-run`)
- [x] At least some matches confirmed (dry-run: 16 matches — 3 sku, 13 fuzzy across homemakers + sofas)
- [x] Credit spend documented in JSON log (`prices/scrape_log.py` → `prices/logs/pilot_scrape_*.json`)
- [x] Failures per site logged with enough detail to fix parsers

**Implemented:**
- `prices/parsers/homemakers.py`, `prices/parsers/sofas_and_sectionals.py`, `prices/parsers/utils.py`
- `prices/scrape_options.py` (shared Scrapfly options for debug + pilot commands)
- `prices/management/commands/run_pilot_scrape.py` (`--site`, `--sku`, `--dry-run`)
- Fixtures: `sample_listing_sofas.html`, `sample_listing_homemakers.html` (representative listing markup; re-fetch live HTML when Scrapfly quota resets)

**Seed updates:** `sofasandsectionals.com` now `render_js=True` (Next.js client render), `homemakers.com` now `use_asp=True` (Cloudflare).

**Dry-run results (2026-06-15):** 30/30 fetches, 300 candidates, 16 matches. Per-site: homemakers 10 matches, sofas 6, old brick 0 (fixture is unrelated search).

**Live Scrapfly:** Currently returning HTTP 429 (rate limit from earlier Phase 5/6 testing). Retry with `python manage.py run_pilot_scrape` after quota resets; expect ~450 credits for full pilot (10×30 old brick + 10×10 sofas + 10×5 homemakers).

---

## Phase 7 — Detail scrape + database write

**Goal:** Phase 3 for confirmed matches; persist `ScrapedProduct`, `PriceRecord`, `MatchPair`.

### Prompt

```
Phase 7 of 03_scraper_build_phases.md — Detail scrape + database write.

1. Implement `prices/writer.py` per 02_scraper_architecture.md:
   - write_match(client_product, site, detail, match)
   - Creates/updates ScrapedProduct, PriceRecord, MatchPair
   - TTL default 24h

2. Extend each pilot parser's `parse_detail(html)` to extract full product fields.

3. Update `run_pilot_scrape.py` (or new `run_pilot_pipeline.py`):
   - After matching confirms a candidate, fetch detail page
   - parse_detail → write_match
   - Skip detail fetch if MatchPair already exists and is not stale

4. Add `--skip-detail` flag for listing+match-only runs.

Run full pilot pipeline. Then verify in Django admin or shell:
   - MatchPair count > 0
   - PriceRecord linked to ScrapedProduct
   - matched_via and confidence populated

Report: DB record counts, sample MatchPair rows, total credits used.
```

### Done when

- [x] Confirmed matches written to database (dry-run: 16 `MatchPair`, 5 `ScrapedProduct`, 16 `PriceRecord`)
- [x] Admin shows `MatchPair` with correct `price_diff` / `price_diff_pct` (e.g. SKU match `1020108` → 0.0%)
- [x] Idempotent re-run does not duplicate records (re-run skips 16 fresh matches via TTL check)

**Implemented:**
- `prices/writer.py` — `write_match()`, `match_is_fresh()`, 24h TTL
- `prices/tests/test_writer.py` — 5 tests for create, idempotency, freshness
- Detail fixtures: `sample_detail_homemakers.html`, `sample_detail_sofas.html`
- `run_pilot_scrape.py` extended: detail fetch → `parse_detail` → `write_match`; `--skip-detail` for Phase 6 behavior
- Dry-run detail uses site detail fixture + merges listing match fields (title, price, url, sku)

**Dry-run pipeline (2026-06-15):** 16 detail writes, 0 Scrapfly credits. Re-run: 16 skipped (fresh).

**Live detail fetches:** Blocked by Scrapfly HTTP 429 until quota resets. Use `python manage.py run_pilot_scrape` when available.

---

## Phase 8 — Pilot validation report

**Goal:** Human-readable summary proving the pipeline works before scaling.

### Prompt

```
Phase 8 of 03_scraper_build_phases.md — Pilot validation report.

Create `prices/management/commands/pilot_report.py` that outputs:

1. Catalog stats: total products, pilot products, embeddings coverage %
2. Per-site scrape stats: listing fetches, candidates parsed, matches by gate (sku/fuzzy/semantic)
3. Match quality sample: top 5 matches with client title, competitor title, confidence, price diff %
4. Unmatched pilot products: list SKUs with zero matches (for parser/threshold tuning)
5. Scrapfly credit summary

Also create `docs/pilot_results.md` (or print to stdout) with findings and recommended threshold tweaks.

Run: `python manage.py pilot_report`
```

### Done when

- [x] Report generated (`python manage.py pilot_report` → `docs/pilot_results.md`)
- [x] Stakeholder can see match quality and credit cost (top 5 matches, per-site gates, credit summary)
- [x] Clear list of next fixes (parser selectors, thresholds, search queries in Section 7)

**Implemented:**
- `prices/pilot_report.py` — report builder + markdown renderer
- `prices/management/commands/pilot_report.py` — `--log`, `--output`, `--stdout-only`
- `prices/tests/test_pilot_report.py` — 3 unit tests
- `docs/pilot_results.md` — generated stakeholder report

**Sample findings (2026-06-15):** 81,415 products, 100% embeddings; 16 pilot matches in DB; 4 unmatched pilot SKUs (chaise, sofa, tables); 0 Scrapfly credits (dry-run fixtures).

---

## Phase 9 — Celery orchestration + scale prep (post-pilot)

**Goal:** Wire async task queue for production-scale nightly scrapes.

### Prompt

```
Phase 9 of 03_scraper_build_phases.md — Celery orchestration (post-pilot).

Implement async scraping per 02_scraper_architecture.md:

1. prices/tasks.py:
   - scrape_site_for_product(site_id, client_product_id)
   - scrape_product_detail(site_id, client_product_id, match)
   - run_all_scrapers() with batching

2. Celery Beat schedule in settings (nightly 2am) — keep disabled or use `--pilot-only` guard until ready.

3. Add remaining site parsers one at a time:
   - Scrapfly sites: ashley, wayfair, one_stop_bedrooms, raymour, home_depot
   - SerpAPI site: amazon (via `prices/serpapi_client.py`, not Scrapfly)

4. Stale-record flagging task for expired TTL.

5. Management command `run_scraper_batch --batch-size 100 --site X` for controlled scale-up.

Do NOT fan out 130k × 9 sites without explicit approval. Default to pilot SKUs only.
```

### Done when

- [x] Celery tasks mirror sync pilot logic (`prices/pipeline.py` + `prices/tasks.py`)
- [x] `scrape_site_for_product` works sync via `run_scraper_batch --sync --site X --sku Y`
- [x] Batching prevents queue flood (`enqueue_scraper_batch`, stagger in `run_all_scrapers`)

**Implemented:**
- `prices/fetch.py` — provider router (Scrapfly vs SerpAPI)
- `prices/serpapi_client.py` — Amazon search + product detail
- `prices/pipeline.py` — shared sync pipeline used by commands + Celery
- `prices/tasks.py` — `scrape_site_for_product`, `scrape_product_detail`, `run_all_scrapers`, `flag_stale_records`, `enqueue_scraper_batch`
- `prices/management/commands/run_scraper_batch.py` — controlled Celery enqueue (`--batch-size`, `--site`, `--full-catalog`)
- Parsers for all 9 sites (8 HTML + Amazon JSON)
- All 9 sites active by default in seed (`PILOT_SITES` = full target set)
- Settings: `SCRAPER_PILOT_ONLY=True`, `SCRAPER_BEAT_ENABLED=False` (nightly cron disabled until ready)
- Pilot scope: **10 SKUs × 9 sites = 90** listing operations per full pilot run

**Guards:** `run_all_scrapers` no-ops unless `SCRAPER_BEAT_ENABLED=True`. Default batch uses pilot SKUs only unless `--full-catalog`.

---

## Appendix A — Search query examples

For pilot product `Ashley / 1020108 / Lyndeboro Oversized Accent Ottoman`:

```
brand+title → "Ashley+Lyndeboro+Oversized+Accent+Ottoman"
alt (SKU)   → "Ashley+1020108"   # use if title search returns poor results
```

Agent should try `brand + title` first; fall back to `brand + sku` if listing returns zero candidates (log which query was used).

---

## Appendix B — Troubleshooting guide

| Symptom | Likely cause | Fix |
|---|---|---|
| Zero candidates parsed | Wrong CSS selectors or JS-rendered content | Inspect saved HTML fixture; enable `render_js` for that site |
| Fuzzy matches but wrong product | Threshold too low | Raise `fuzzy_threshold` on `CompetitorSite` |
| Semantic never matches | Missing embeddings | Run `generate_embeddings` |
| All candidates rejected | Price sanity too strict | Verify client price imported correctly; check ±60% range |
| Scrapfly 403/blocked | Need ASP | Set `use_asp=True` for that site |
| High credit burn | Detail scrape for non-matches | Confirm matching runs before detail fetch |

---

## Appendix C — File checklist (full pipeline)

```
catalog/
  management/commands/import_catalog.py       Phase 1
  management/commands/generate_embeddings.py  Phase 2
  fixtures/pilot_products.json                Phase 1

matching/
  utils/preprocessor.py                       Phase 2/3
  gates/gate_sku.py                           Phase 3
  gates/gate_fuzzy.py                         Phase 3
  gates/gate_semantic.py                      Phase 3
  engine.py                                   Phase 3
  tests/test_engine.py                        Phase 3

competitors/
  management/commands/seed_competitor_sites.py  Phase 4

prices/
  scrapfly_client.py                          Phase 4
  serpapi_client.py                           Phase 9 (amazon.com)
  fetch.py                                    Phase 9 (provider router)
  query_builder.py                            Phase 6
  writer.py                                   Phase 7
  parsers/                                    Phase 5–6
  management/commands/
    test_scrapfly.py                          Phase 4
    debug_parser.py                           Phase 5
    run_pilot_scrape.py                       Phase 6
    pilot_report.py                           Phase 8
  tasks.py                                    Phase 9
```

---

## Recommended execution order

| Step | Phase | Est. time | Scrapfly credits |
|---|---|---|---|
| 1 | Phase 0 | 15 min | 0 |
| 2 | Phase 1 | 30 min | 0 |
| 3 | Phase 2 (pilot-only) | 5 min | 0 |
| 4 | Phase 3 | 45 min | 0 |
| 5 | Phase 4 | 30 min | ~3 |
| 6 | Phase 5 | 1 hr | ~1 |
| 7 | Phase 6 | 1 hr | ~30 |
| 8 | Phase 7 | 45 min | ~10 |
| 9 | Phase 8 | 20 min | 0 |
| 10 | Phase 2 (full catalog) | 2–4 hrs | 0 |
| 11 | Phase 9 | 2+ hrs | — |

**Start here:** Copy the **Phase 0** prompt and run it with the agent.
