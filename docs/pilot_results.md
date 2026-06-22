# Pilot Validation Report

Generated: 2026-06-15T14:52:28.471495+00:00

## 1. Catalog stats

| Metric | Value |
|--------|-------|
| Total catalog products | 81,415 |
| Pilot SKUs (fixture) | 10 |
| Pilot SKUs in database | 10 |
| Products with embeddings | 81,415 |
| Embedding coverage | 100.0% |

## 2. Per-site scrape stats

Source log: `pilot_scrape_phase7-run2.json`

| Site | Listing fetches | Failures | Candidates | Matches | SKU | Fuzzy | Semantic |
|------|-----------------|----------|------------|---------|-----|-------|----------|
| homemakers.com | 10 | 0 | 30 | 10 | 3 | 7 | 0 |
| oldbrickfurniture.com | 10 | 0 | 240 | 0 | 0 | 0 | 0 |
| sofasandsectionals.com | 10 | 0 | 30 | 6 | 0 | 6 | 0 |

**Run summary:**
- Total listing fetches: 30
- Successful: 30 | Failed: 0
- Detail writes: 0 | Skipped (fresh): 16

## 3. Match quality sample (top 5 by confidence)

| SKU | Client title | Competitor | Gate | Confidence | Price diff % |
|-----|--------------|------------|------|------------|--------------|
| 2720211 | Neira Storage Ottoman | Ashley Neira Storage Ottoman | sku | 1.00 | 0.0% |
| 1020108 | Lyndeboro Oversized Accent Ottoman | Ashley Lyndeboro Oversized Accent Ottoma | sku | 1.00 | 0.0% |
| 1020208 | Lyndeboro Oversized Accent Ottoman | Ashley Lyndeboro Oversized Accent Ottoma | fuzzy | 1.00 | 0.0% |
| 2720211 | Neira Storage Ottoman | Neira Storage Ottoman | fuzzy | 1.00 | 0.0% |
| 3492708 | Pitkin Oversized Accent Ottoman | Pitkin Oversized Accent Ottoman | fuzzy | 1.00 | 0.0% |

**Database records:**
- ScrapedProduct: 5
- PriceRecord: 16
- MatchPair (pilot): 16 / 16 total

## 4. Unmatched pilot products

| SKU | Brand | Title | Price |
|-----|-------|-------|-------|
| 1700316 | Benchcraft | Barlin Mills LAF Corner Chaise | $464.00 |
| 1700366 | Benchcraft | Barlin Mills LAF Sofa | $464.00 |
| 1934-01-01 0:00:00 | Ashley | 1934-1 Fairview Cocktail Table 50X28X18.5 Ash | $298.00 |
| 1934-03-01 0:00:00 | Ashley | 1934-3 Fairview End Table 24X24X24 Ash | $248.00 |

## 5. Scrapfly credit summary

**Total credits (all logs):** 0

| Log file | Dry-run | Credits | Detail writes |
|----------|---------|---------|---------------|
| pilot_scrape_phase7-run2.json | True | 0 | 0 |
| pilot_scrape_phase7-run1.json | True | 0 | 16 |
| pilot_scrape_20260615T135833Z.json | False | 0 | 0 |
| pilot_scrape_20260615T135813Z.json | True | 0 | 0 |

## 6. Active site configuration

| Site | Fuzzy threshold | render_js | use_asp | Credits/req |
|------|-----------------|-----------|---------|-------------|
| homemakers.com | 82 | False | True | 5 |
| oldbrickfurniture.com | 82 | True | True | 30 |
| sofasandsectionals.com | 82 | True | False | 10 |

## 7. Recommended next fixes

- Latest scrape log is a dry-run using static fixtures. Re-run live after Scrapfly quota resets to validate real HTML selectors and match quality.
- **oldbrickfurniture.com**: Candidates parsed but no matches — tune search queries, fuzzy threshold, or price tolerance.
- **oldbrickfurniture.com**: Listing fixture may not match pilot search queries. Fetch live HTML for pilot SKUs; confirm `render_js=True`, `use_asp=True`, 8s wait.
- **homemakers.com**: Many fuzzy matches vs SKU — verify `data-pid` on listing tiles maps to client SKU or manufacturer PN for Gate 1.
- Fuzzy gate dominates SKU gate — consider tightening `fuzzy_threshold` (default 82) on sites with high false-positive risk after live validation.
- **Unmatched pilot SKUs** (4): 1700316, 1700366, 1934-01-01 0:00:00, 1934-03-01 0:00:00 — expand search terms (brand + title) or add category-specific queries.
