from __future__ import annotations

import logging

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from catalog.models import ClientProduct
from catalog.pilot_scope import load_pilot_models
from competitors.models import CompetitorSite
from matching.models import MatchPair
from prices.fetch import fetch_detail
from prices.models import PriceRecord
from prices.parsers import get_parser
from prices.parsers.generic_html import merge_detail_with_match
from prices.pipeline import scrape_site_for_product as run_scrape_pipeline
from prices.writer import match_is_fresh, write_match

logger = logging.getLogger(__name__)

DEFAULT_BATCH_SIZE = 100
TASK_STAGGER_SECONDS = 0.25


def get_active_scrape_sites() -> list[CompetitorSite]:
    return list(CompetitorSite.objects.filter(is_active=True).order_by('id'))


def _product_ids_for_scope(pilot_only: bool) -> list[int]:
    if pilot_only:
        models = load_pilot_models()
        return list(
            ClientProduct.objects.filter(model__in=models).order_by('id').values_list('id', flat=True)
        )
    return list(ClientProduct.objects.order_by('id').values_list('id', flat=True))


@shared_task(bind=True, max_retries=3, default_retry_delay=60, name='prices.tasks.scrape_site_for_product')
def scrape_site_for_product(self, site_id: int, client_product_id: int, skip_detail: bool = False):
    """Phase 1 + 2 (+ optional 3) for one (site, client_product) pair."""
    site = CompetitorSite.objects.get(id=site_id)
    product = ClientProduct.objects.get(id=client_product_id)

    try:
        result = run_scrape_pipeline(
            site,
            product,
            dry_run=False,
            skip_detail=skip_detail,
            write_db=not skip_detail,
        )
        if result.error:
            raise RuntimeError(result.error)
        return {
            'model': result.model,
            'site': result.site,
            'candidate_count': result.candidate_count,
            'match_count': len(result.matches),
            'api_cost': result.api_cost,
        }
    except Exception as exc:
        logger.exception('scrape_site_for_product failed site=%s product=%s', site_id, client_product_id)
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=3, default_retry_delay=120, name='prices.tasks.scrape_product_detail')
def scrape_product_detail(self, site_id: int, client_product_id: int, match: dict):
    """Phase 3 — detail fetch and DB write for a confirmed match."""
    site = CompetitorSite.objects.get(id=site_id)
    product = ClientProduct.objects.get(id=client_product_id)

    if match_is_fresh(product, site, match.get('url', '')):
        return {'status': 'skipped_fresh', 'url': match.get('url')}

    try:
        fetch_result = fetch_detail(site, match)
        parser = get_parser(site.name)
        detail = merge_detail_with_match(parser.parse_detail(fetch_result.payload), match)
        pair = write_match(product, site, detail, match)
        return {
            'status': 'written',
            'url': detail.get('url'),
            'api_cost': fetch_result.api_cost,
            'match_pair_id': pair.id,
        }
    except Exception as exc:
        logger.exception('scrape_product_detail failed site=%s product=%s', site_id, client_product_id)
        raise self.retry(exc=exc)


@shared_task(name='prices.tasks.flag_stale_records')
def flag_stale_records():
    """Mark expired MatchPair and PriceRecord rows as stale."""
    now = timezone.now()
    pairs_updated = MatchPair.objects.filter(is_stale=False, ttl_expires_at__lt=now).update(is_stale=True)
    prices_updated = PriceRecord.objects.filter(is_stale=False, ttl_expires_at__lt=now).update(is_stale=True)
    return {'match_pairs': pairs_updated, 'price_records': prices_updated}


@shared_task(name='prices.tasks.run_all_scrapers')
def run_all_scrapers(batch_size: int | None = None, pilot_only: bool | None = None):
    """Fan out scrape tasks with stagger. Guarded by SCRAPER_BEAT_ENABLED."""
    if not getattr(settings, 'SCRAPER_BEAT_ENABLED', False):
        logger.warning('SCRAPER_BEAT_ENABLED is False; run_all_scrapers exiting without enqueue.')
        return {'status': 'disabled', 'enqueued': 0}

    if pilot_only is None:
        pilot_only = getattr(settings, 'SCRAPER_PILOT_ONLY', True)

    sites = get_active_scrape_sites()
    product_ids = _product_ids_for_scope(pilot_only)
    batch_size = batch_size or getattr(settings, 'SCRAPER_BATCH_SIZE', DEFAULT_BATCH_SIZE)

    enqueued = 0
    stagger = 0
    for site in sites:
        for index in range(0, len(product_ids), batch_size):
            batch = product_ids[index:index + batch_size]
            for product_id in batch:
                scrape_site_for_product.apply_async(
                    args=[site.id, product_id],
                    countdown=stagger * TASK_STAGGER_SECONDS,
                )
                stagger += 1
                enqueued += 1

    return {
        'status': 'enqueued',
        'enqueued': enqueued,
        'sites': len(sites),
        'products': len(product_ids),
        'pilot_only': pilot_only,
        'batch_size': batch_size,
    }


@shared_task(name='prices.tasks.enqueue_scraper_batch')
def enqueue_scraper_batch(
    site_id: int | None = None,
    batch_size: int = DEFAULT_BATCH_SIZE,
    pilot_only: bool = True,
    offset: int = 0,
):
    """Enqueue a controlled batch slice."""
    sites = get_active_scrape_sites()
    if site_id is not None:
        sites = [s for s in sites if s.id == site_id]

    product_ids = _product_ids_for_scope(pilot_only)
    slice_ids = product_ids[offset:offset + batch_size]
    enqueued = 0
    for site in sites:
        for product_id in slice_ids:
            scrape_site_for_product.delay(site.id, product_id)
            enqueued += 1

    return {
        'enqueued': enqueued,
        'sites': len(sites),
        'products_in_batch': len(slice_ids),
        'offset': offset,
        'pilot_only': pilot_only,
    }
