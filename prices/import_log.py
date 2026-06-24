"""Import listing-level matches from a pilot scrape JSON log into the database."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import timezone as dt_timezone
from pathlib import Path

from django.utils import timezone
from django.utils.dateparse import parse_datetime

from catalog.models import ClientProduct
from competitors.models import CompetitorSite
from prices.scrapers.wayfair.urls import canonical_wayfair_url
from prices.writer import match_is_fresh, write_match


def canonical_competitor_url(site_name: str, url: str) -> str:
    if site_name == 'wayfair.com':
        return canonical_wayfair_url(url)
    return url


def extract_entry_matches(entry: dict) -> list[dict]:
    """Return confirmed matches from log entry (matches[] or matched candidates)."""
    matches = entry.get('matches') or []
    if matches:
        return matches
    return [
        {
            'title': candidate['title'],
            'price': candidate['price'],
            'url': candidate['url'],
            'gate': candidate['gate'],
            'confidence': candidate.get('confidence') or candidate.get('semantic_score'),
        }
        for candidate in entry.get('candidates', [])
        if candidate.get('matched')
    ]


def _candidate_by_url(entry: dict) -> dict[str, dict]:
    return {candidate['url']: candidate for candidate in entry.get('candidates', []) if candidate.get('url')}


def build_detail_from_match(entry: dict, match: dict) -> dict:
    url = canonical_competitor_url(entry['site'], match['url'])
    detail = {
        'title': match['title'],
        'price': match['price'],
        'url': url,
        'sku': match.get('sku') or '',
    }
    raw_url = match.get('url')
    if not detail['sku'] and raw_url:
        candidate = _candidate_by_url(entry).get(raw_url)
        if candidate:
            detail['sku'] = candidate.get('sku') or ''
    return detail


def build_match_dict(match: dict) -> dict:
    confidence = match.get('confidence')
    if confidence is None:
        confidence = match.get('semantic_score')
    if confidence is None:
        raise ValueError('match dict must include confidence or semantic_score')
    return {
        'gate': match['gate'],
        'confidence': confidence,
    }


def resolve_scraped_at(log: dict) -> datetime:
    for key in ('finished_at', 'started_at'):
        value = log.get(key)
        if value:
            parsed = parse_datetime(value)
            if parsed:
                if timezone.is_naive(parsed):
                    return timezone.make_aware(parsed, dt_timezone.utc)
                return parsed
    return timezone.now()


@dataclass
class ImportResult:
    written: int = 0
    skipped_fresh: int = 0
    skipped_missing_product: int = 0
    skipped_missing_site: int = 0
    skipped_no_matches: int = 0
    errors: list[str] = field(default_factory=list)


def import_pilot_scrape_log(
    log: dict,
    *,
    force: bool = False,
    dry_run: bool = False,
) -> ImportResult:
    """
    Persist listing-level match data from a pilot scrape log.

    Uses title/price/url from each confirmed match (detail-page fetch not required).
    """
    result = ImportResult()
    scraped_at = resolve_scraped_at(log)

    for entry in log.get('entries', []):
        if entry.get('error'):
            result.errors.append(
                f"{entry.get('model')} @ {entry.get('site')}: entry error — {entry['error']}"
            )
            continue

        matches = extract_entry_matches(entry)
        if not matches:
            result.skipped_no_matches += 1
            continue

        try:
            product = ClientProduct.objects.get(model=entry['model'])
        except ClientProduct.DoesNotExist:
            result.skipped_missing_product += len(matches)
            result.errors.append(f"ClientProduct not found: {entry['model']}")
            continue

        try:
            site = CompetitorSite.objects.get(name=entry['site'])
        except CompetitorSite.DoesNotExist:
            result.skipped_missing_site += len(matches)
            result.errors.append(f"CompetitorSite not found: {entry['site']}")
            continue

        for match in matches:
            try:
                detail = build_detail_from_match(entry, match)
                match_dict = build_match_dict(match)
            except (KeyError, ValueError, TypeError) as exc:
                result.errors.append(
                    f"{entry['model']} @ {entry['site']}: invalid match — {exc}"
                )
                continue

            if not force and match_is_fresh(product, site, detail['url']):
                result.skipped_fresh += 1
                continue

            if dry_run:
                result.written += 1
                continue

            write_match(
                product,
                site,
                detail,
                match_dict,
                scraped_at=scraped_at,
            )
            result.written += 1

    return result


def load_pilot_scrape_log(path: Path | str) -> dict:
    return json.loads(Path(path).read_text(encoding='utf-8'))
