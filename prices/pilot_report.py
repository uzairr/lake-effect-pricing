import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from catalog.models import ClientProduct
from competitors.models import CompetitorSite
from matching.models import MatchPair
from prices.models import PriceRecord, ScrapedProduct

from catalog.pilot_scope import load_pilot_models

LOG_DIR = Path(__file__).resolve().parent / 'logs'
DEFAULT_OUTPUT_PATH = Path(__file__).resolve().parent.parent / 'docs' / 'pilot_results.md'


@dataclass
class CatalogStats:
    total_products: int
    pilot_products: int
    pilot_in_db: int
    embeddings_count: int
    embeddings_pct: float


@dataclass
class SiteScrapeStats:
    site: str
    listing_fetches: int = 0
    failed_fetches: int = 0
    candidates: int = 0
    matches: int = 0
    matches_by_gate: dict[str, int] = field(default_factory=lambda: defaultdict(int))


@dataclass
class CreditSummary:
    total_credits: int
    log_files: list[str]
    per_log: list[dict]


def get_catalog_stats(pilot_models: list[str] | None = None) -> CatalogStats:
    pilot_models = pilot_models or load_pilot_models()
    total = ClientProduct.objects.count()
    pilot_in_db = ClientProduct.objects.filter(model__in=pilot_models).count()
    embeddings_count = ClientProduct.objects.filter(embedding__isnull=False).count()
    embeddings_pct = (embeddings_count / total * 100) if total else 0.0
    return CatalogStats(
        total_products=total,
        pilot_products=len(pilot_models),
        pilot_in_db=pilot_in_db,
        embeddings_count=embeddings_count,
        embeddings_pct=round(embeddings_pct, 2),
    )


def find_scrape_logs(log_dir: Path | None = None) -> list[Path]:
    log_dir = log_dir or LOG_DIR
    if not log_dir.exists():
        return []
    return sorted(log_dir.glob('pilot_scrape_*.json'), key=lambda p: p.stat().st_mtime, reverse=True)


def load_scrape_log(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8'))


def aggregate_log_per_site(log: dict) -> dict[str, SiteScrapeStats]:
    per_site: dict[str, SiteScrapeStats] = {}

    for entry in log.get('entries', []):
        site_name = entry['site']
        stats = per_site.setdefault(site_name, SiteScrapeStats(site=site_name))
        stats.listing_fetches += 1
        if entry.get('error'):
            stats.failed_fetches += 1
        stats.candidates += entry.get('candidate_count', 0)
        for match in entry.get('matches', []):
            stats.matches += 1
            gate = match.get('gate', 'unknown')
            stats.matches_by_gate[gate] += 1

    return per_site


def aggregate_credit_summary(log_paths: list[Path] | None = None) -> CreditSummary:
    log_paths = log_paths or find_scrape_logs()
    per_log = []
    total = 0
    for path in log_paths:
        log = load_scrape_log(path)
        credits = log.get('summary', {}).get('scrapfly_credits', 0) or 0
        total += credits
        per_log.append({
            'file': path.name,
            'started_at': log.get('started_at'),
            'dry_run': log.get('dry_run', False),
            'credits': credits,
            'detail_writes': log.get('summary', {}).get('detail_writes', 0),
        })
    return CreditSummary(
        total_credits=total,
        log_files=[p.name for p in log_paths],
        per_log=per_log,
    )


def get_match_quality_sample(pilot_models: list[str] | None = None, limit: int = 5) -> list[MatchPair]:
    pilot_models = pilot_models or load_pilot_models()
    return list(
        MatchPair.objects.filter(client_product__model__in=pilot_models)
        .select_related('client_product', 'competitor_site')
        .order_by('-confidence')[:limit]
    )


def get_unmatched_pilot_models(pilot_models: list[str] | None = None) -> list[dict]:
    pilot_models = pilot_models or load_pilot_models()
    matched_models = set(
        MatchPair.objects.filter(client_product__model__in=pilot_models)
        .values_list('client_product__model', flat=True)
        .distinct()
    )
    unmatched = []
    for product in ClientProduct.objects.filter(model__in=pilot_models).order_by('model'):
        if product.model not in matched_models:
            unmatched.append({
                'model': product.model,
                'manufacturer': product.manufacturer,
                'short_description': product.short_description,
                'price': str(product.price),
            })
    return unmatched


def get_db_counts() -> dict:
    return {
        'scraped_products': ScrapedProduct.objects.count(),
        'price_records': PriceRecord.objects.count(),
        'match_pairs': MatchPair.objects.count(),
        'pilot_match_pairs': MatchPair.objects.filter(
            client_product__model__in=load_pilot_models()
        ).count(),
    }


def build_recommendations(
    per_site: dict[str, SiteScrapeStats],
    unmatched: list[dict],
    credit_summary: CreditSummary,
    latest_log: dict | None,
) -> list[str]:
    recs = []

    if not latest_log:
        recs.append('Run `python manage.py run_pilot_scrape` (live or `--dry-run`) to produce scrape logs.')
        return recs

    if latest_log.get('dry_run'):
        recs.append(
            'Latest scrape log is a dry-run using static fixtures. Re-run live after Scrapfly quota resets '
            'to validate real HTML selectors and match quality.'
        )

    for site_name, stats in per_site.items():
        if stats.listing_fetches and stats.candidates == 0:
            recs.append(
                f'**{site_name}**: Parser returned zero candidates — inspect listing HTML and update selectors.'
            )
        elif stats.listing_fetches and stats.matches == 0:
            recs.append(
                f'**{site_name}**: Candidates parsed but no matches — tune search queries, '
                f'fuzzy threshold, or price tolerance.'
            )

    old_brick = per_site.get('oldbrickfurniture.com')
    if old_brick and old_brick.candidates > 0 and old_brick.matches == 0:
        recs.append(
            '**oldbrickfurniture.com**: Listing fixture may not match pilot search queries. '
            'Fetch live HTML for pilot SKUs; confirm `render_js=True`, `use_asp=True`, 8s wait.'
        )

    homemakers = per_site.get('homemakers.com')
    if homemakers and homemakers.matches_by_gate.get('semantic', 0) > homemakers.matches_by_gate.get('sku', 0):
        recs.append(
            '**homemakers.com**: Mostly semantic matches — verify `data-pid` on listing tiles maps to '
            'client model when available.'
        )

    fuzzy_matches = (latest_log.get('summary', {}).get('matches_by_gate', {}).get('fuzzy', 0))
    sku_matches = (latest_log.get('summary', {}).get('matches_by_gate', {}).get('sku', 0))
    if fuzzy_matches > sku_matches * 2 and fuzzy_matches > 0:
        recs.append(
            'Legacy fuzzy matches dominate logs — re-run pilot scrape after semantic-only matcher rollout.'
        )

    if unmatched:
        models = ', '.join(item['model'] for item in unmatched[:5])
        suffix = '...' if len(unmatched) > 5 else ''
        recs.append(
            f'**Unmatched pilot models** ({len(unmatched)}): {models}{suffix} — expand search terms '
            '(manufacturer + short description) or add category-specific queries.'
        )

    if credit_summary.total_credits == 0 and not latest_log.get('dry_run'):
        recs.append('No Scrapfly credits recorded — check `X-Scrapfly-Api-Cost` logging in `scrapfly_client.py`.')

    live_429 = any(
        '429' in (entry.get('error') or '') or 'Empty HTML' in (entry.get('error') or '')
        for entry in latest_log.get('entries', [])
    )
    if live_429:
        recs.append(
            'Recent live fetches hit Scrapfly rate limits (HTTP 429). Add delays between requests '
            'or wait for quota reset before scaling.'
        )

    if not recs:
        recs.append('Pilot pipeline looks healthy. Proceed to Phase 9 Celery orchestration.')

    return recs


def build_report(log_path: Path | None = None) -> dict:
    pilot_models = load_pilot_models()
    catalog = get_catalog_stats(pilot_models)
    logs = find_scrape_logs()

    if log_path:
        latest_log = load_scrape_log(log_path)
        latest_log_path = log_path
    elif logs:
        latest_log_path = logs[0]
        latest_log = load_scrape_log(latest_log_path)
    else:
        latest_log = None
        latest_log_path = None

    per_site = aggregate_log_per_site(latest_log) if latest_log else {}
    credit_summary = aggregate_credit_summary(logs)
    match_sample = get_match_quality_sample(pilot_models)
    unmatched = get_unmatched_pilot_models(pilot_models)
    recommendations = build_recommendations(per_site, unmatched, credit_summary, latest_log)

    active_sites = CompetitorSite.objects.filter(is_active=True).order_by('name')
    site_configs = [
        {
            'name': site.name,
            'fuzzy_threshold': site.fuzzy_threshold,
            'render_js': site.render_js,
            'use_asp': site.use_asp,
            'credits_per_req': site.credits_per_req,
        }
        for site in active_sites
    ]

    return {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'catalog': catalog,
        'latest_log': latest_log_path.name if latest_log_path else None,
        'latest_log_summary': latest_log.get('summary') if latest_log else None,
        'per_site': per_site,
        'credit_summary': credit_summary,
        'match_sample': match_sample,
        'unmatched': unmatched,
        'db_counts': get_db_counts(),
        'site_configs': site_configs,
        'recommendations': recommendations,
    }


def render_markdown(report: dict) -> str:
    catalog = report['catalog']
    lines = [
        '# Pilot Validation Report',
        '',
        f'Generated: {report["generated_at"]}',
        '',
        '## 1. Catalog stats',
        '',
        f'| Metric | Value |',
        f'|--------|-------|',
        f'| Total catalog products | {catalog.total_products:,} |',
        f'| Pilot models (fixture) | {catalog.pilot_products} |',
        f'| Pilot models in database | {catalog.pilot_in_db} |',
        f'| Products with embeddings | {catalog.embeddings_count:,} |',
        f'| Embedding coverage | {catalog.embeddings_pct}% |',
        '',
    ]

    lines.extend(['## 2. Per-site scrape stats', ''])
    if report['latest_log']:
        lines.append(f'Source log: `{report["latest_log"]}`')
        lines.append('')
    else:
        lines.append('_No scrape logs found in `prices/logs/`._')
        lines.append('')

    if report['per_site']:
        lines.append('| Site | Listing fetches | Failures | Candidates | Matches | Exact | Semantic |')
        lines.append('|------|-----------------|----------|------------|---------|-----|-------|----------|')
        for site_name in sorted(report['per_site']):
            stats = report['per_site'][site_name]
            gates = stats.matches_by_gate
            lines.append(
                f'| {site_name} | {stats.listing_fetches} | {stats.failed_fetches} | '
                f'{stats.candidates} | {stats.matches} | {gates.get("sku", 0)} | '
                f'{gates.get("semantic", 0)} |'
            )
        lines.append('')

    summary = report.get('latest_log_summary') or {}
    if summary:
        lines.extend([
            '**Run summary:**',
            f'- Total listing fetches: {summary.get("total_fetches", 0)}',
            f'- Successful: {summary.get("successful_fetches", 0)} | Failed: {summary.get("failed_fetches", 0)}',
            f'- Detail writes: {summary.get("detail_writes", 0)} | Skipped (fresh): {summary.get("detail_skipped_fresh", 0)}',
            '',
        ])

    lines.extend(['## 3. Match quality sample (top 5 by confidence)', ''])
    if report['match_sample']:
        lines.append('| Model | Client product | Competitor | Gate | Confidence | Price diff % |')
        lines.append('|-------|----------------|------------|------|------------|--------------|')
        for pair in report['match_sample']:
            client_title = pair.client_product.short_description[:40]
            comp_title = pair.competitor_title[:40]
            lines.append(
                f'| {pair.client_product.model} | {client_title} | {comp_title} | '
                f'{pair.matched_via} | {pair.confidence:.2f} | {pair.price_diff_pct:.1f}% |'
            )
        lines.append('')
    else:
        lines.append('_No MatchPair rows in database yet._')
        lines.append('')

    db = report['db_counts']
    lines.extend([
        '**Database records:**',
        f'- ScrapedProduct: {db["scraped_products"]}',
        f'- PriceRecord: {db["price_records"]}',
        f'- MatchPair (pilot): {db["pilot_match_pairs"]} / {db["match_pairs"]} total',
        '',
    ])

    lines.extend(['## 4. Unmatched pilot products', ''])
    if report['unmatched']:
        lines.append('| Model | Manufacturer | Short description | Price |')
        lines.append('|-------|--------------|-----------------|-------|')
        for item in report['unmatched']:
            title = item['short_description'][:50]
            lines.append(
                f'| {item["model"]} | {item["manufacturer"]} | {title} | ${item["price"]} |'
            )
        lines.append('')
    else:
        lines.append('All pilot models have at least one confirmed match.')
        lines.append('')

    lines.extend(['## 5. Scrapfly credit summary', ''])
    credits = report['credit_summary']
    lines.append(f'**Total credits (all logs):** {credits.total_credits}')
    lines.append('')
    if credits.per_log:
        lines.append('| Log file | Dry-run | Credits | Detail writes |')
        lines.append('|----------|---------|---------|---------------|')
        for entry in credits.per_log[:10]:
            lines.append(
                f'| {entry["file"]} | {entry["dry_run"]} | {entry["credits"]} | {entry["detail_writes"]} |'
            )
        lines.append('')
    else:
        lines.append('_No scrape logs found._')
        lines.append('')

    lines.extend(['## 6. Active site configuration', ''])
    if report['site_configs']:
        lines.append('| Site | Semantic threshold | render_js | use_asp | Credits/req |')
        lines.append('|------|-----------------|-----------|---------|-------------|')
        for site in report['site_configs']:
            lines.append(
                f'| {site["name"]} | {site["fuzzy_threshold"]} | {site["render_js"]} | '
                f'{site["use_asp"]} | {site["credits_per_req"]} |'
            )
        lines.append('')

    lines.extend(['## 7. Recommended next fixes', ''])
    for rec in report['recommendations']:
        lines.append(f'- {rec}')
    lines.append('')

    return '\n'.join(lines)
