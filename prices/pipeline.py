from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import time

from catalog.models import ClientProduct
from competitors.models import CompetitorSite
from matching.engine import run_with_evaluations as run_matching_with_evaluations
from prices.fetch import WAYFAIR_DETAIL_DELAY_SECONDS, fetch_detail, fetch_listing
from prices.parsers import get_parser
from prices.parsers.generic_html import merge_detail_with_match
from prices.parsers.identifiers import enrich_candidate
from prices.writer import match_is_fresh, write_match

FIXTURES_DIR = Path(__file__).resolve().parent / 'fixtures'

SITE_LISTING_FIXTURES = {
    'oldbrickfurniture.com': 'sample_listing_old_brick.html',
    'sofasandsectionals.com': 'sample_listing_sofas.html',
    'homemakers.com': 'sample_listing_homemakers.html',
    'wayfair.com': 'sample_listing_wayfair.html',
    'amazon.com': 'sample_listing_amazon.json',
}

SITE_DETAIL_FIXTURES = {
    'oldbrickfurniture.com': 'sample_detail_old_brick.html',
    'sofasandsectionals.com': 'sample_detail_sofas.html',
    'homemakers.com': 'sample_detail_homemakers.html',
    'amazon.com': 'sample_detail_amazon.json',
}


@dataclass
class DetailResult:
    status: str
    api_cost: int | None = None
    error: str | None = None


@dataclass
class ScrapePairResult:
    model: str
    site: str
    search_url: str
    source: str
    candidate_count: int = 0
    candidates: list[dict] = field(default_factory=list)
    matches: list[dict] = field(default_factory=list)
    candidate_evaluations: list[dict] = field(default_factory=list)
    api_cost: int | None = None
    error: str | None = None
    detail_results: list[DetailResult] = field(default_factory=list)


def read_fixture(filename: str) -> str:
    path = FIXTURES_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f'Missing fixture: {path}')
    return path.read_text(encoding='utf-8')


def has_listing_fixture(site_name: str) -> bool:
    return site_name in SITE_LISTING_FIXTURES


def fetch_listing_payload(
    site: CompetitorSite,
    product: ClientProduct,
    *,
    dry_run: bool = False,
) -> tuple[object, int | None, str, str]:
    if dry_run:
        fixture_name = SITE_LISTING_FIXTURES.get(site.name)
        if not fixture_name:
            raise FileNotFoundError(
                f'No dry-run listing fixture for {site.name}. '
                'Run live or add a fixture under prices/fixtures/.'
            )
        raw = read_fixture(fixture_name)
        if fixture_name.endswith('.json'):
            import json
            payload = json.loads(raw)
        else:
            payload = raw
        return payload, None, f'fixture:{fixture_name}', 'fixture'

    result = fetch_listing(site, product)
    return result.payload, result.api_cost, result.search_url, result.source


def fetch_detail_payload(
    site: CompetitorSite,
    match: dict,
    *,
    dry_run: bool = False,
) -> tuple[object, int | None]:
    if dry_run:
        fixture_name = SITE_DETAIL_FIXTURES.get(site.name)
        if not fixture_name:
            raise FileNotFoundError(f'No dry-run detail fixture for {site.name}')
        raw = read_fixture(fixture_name)
        if fixture_name.endswith('.json'):
            import json
            payload = json.loads(raw)
        else:
            payload = raw
        return payload, None

    result = fetch_detail(site, match)
    return result.payload, result.api_cost


def process_match_detail(
    product: ClientProduct,
    site: CompetitorSite,
    parser,
    match: dict,
    *,
    dry_run: bool = False,
    write_db: bool = True,
) -> DetailResult:
    if write_db and match_is_fresh(product, site, match['url']):
        return DetailResult(status='skipped_fresh')

    try:
        payload, api_cost = fetch_detail_payload(site, match, dry_run=dry_run)
        detail = parser.parse_detail(payload)
        detail = merge_detail_with_match(detail, match)
        if write_db:
            write_match(product, site, detail, match)
        return DetailResult(status='written', api_cost=api_cost)
    except Exception as exc:
        return DetailResult(status='failed', error=str(exc))


def scrape_site_for_product(
    site: CompetitorSite,
    product: ClientProduct,
    *,
    dry_run: bool = False,
    skip_detail: bool = False,
    write_db: bool = True,
) -> ScrapePairResult:
    parser = get_parser(site.name)
    result = ScrapePairResult(model=product.model, site=site.name, search_url='', source='')

    try:
        payload, api_cost, search_url, source = fetch_listing_payload(
            site, product, dry_run=dry_run
        )
        result.search_url = search_url
        result.source = source
        result.api_cost = api_cost

        candidates = parser.parse_listing(payload)
        matches, candidate_evaluations = run_matching_with_evaluations(
            product, candidates, semantic_threshold=site.fuzzy_threshold
        )

        # For SerpAPI Amazon search results, model numbers are often only available
        # on the product detail payload (product_information). If we didn't match
        # anything from listing-only identifiers, enrich a small number of top
        # candidates with detail-derived model numbers and re-run matching.
        if site.scrape_provider == 'serpapi' and site.name == 'amazon.com' and not matches:
            candidates = self_heal_amazon_candidates_with_detail(site, parser, candidates)
            matches, candidate_evaluations = run_matching_with_evaluations(
                product, candidates, semantic_threshold=site.fuzzy_threshold
            )

        result.candidate_count = len(candidates)
        result.candidates = candidates
        result.matches = matches
        result.candidate_evaluations = candidate_evaluations

        if not skip_detail and write_db:
            for index, match in enumerate(matches):
                detail_result = process_match_detail(
                    product,
                    site,
                    parser,
                    match,
                    dry_run=dry_run,
                    write_db=True,
                )
                result.detail_results.append(detail_result)
                if (
                    site.name == 'wayfair.com'
                    and not dry_run
                    and index < len(matches) - 1
                ):
                    time.sleep(WAYFAIR_DETAIL_DELAY_SECONDS)

    except Exception as exc:
        result.error = str(exc)

    return result


def self_heal_amazon_candidates_with_detail(
    site: CompetitorSite,
    parser,
    candidates: list[dict],
    *,
    max_enrich: int = 5,
) -> list[dict]:
    enriched: list[dict] = []
    for candidate in candidates[:max_enrich]:
        try:
            detail_fetch = fetch_detail(site, candidate)
            detail = parser.parse_detail(detail_fetch.payload)
            merged = {**candidate}
            # Only pull identifier-related fields; keep the listing title/price/url.
            for key in ('model_number', 'asin', 'identifiers'):
                if detail.get(key):
                    merged[key] = detail.get(key)
            merged = enrich_candidate(merged)
            enriched.append(merged)
        except Exception:
            enriched.append(candidate)

    return enriched + candidates[max_enrich:]
