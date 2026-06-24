import json
import time
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from catalog.models import ClientProduct
from catalog.pilot_scope import load_pilot_models
from competitors.models import CompetitorSite
from matching.models import MatchPair
from prices.models import PriceRecord, ScrapedProduct
from prices.parsers import PARSERS, registered_site_names
from prices.pipeline import has_listing_fixture, scrape_site_for_product
from prices.scrape_log import append_detail_result, append_entry, finalize_log, new_run_log, write_log

PILOT_FIXTURE_PATH = Path(__file__).resolve().parents[3] / 'catalog' / 'fixtures' / 'pilot_products.json'
FETCH_DELAY_SECONDS = 2
SITE_FETCH_DELAY_SECONDS = {
    'wayfair.com': 120,
    'sofasandsectionals.com': 5,
}


class Command(BaseCommand):
    help = 'Run pilot listing scrape, matching, detail fetch, and DB write (pilot models x active sites)'

    def add_arguments(self, parser):
        parser.add_argument('--site', type=str, help='Limit to one competitor site name')
        parser.add_argument('--model', type=str, help='Limit to one client product model')
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Use saved fixtures where available (no API credits)',
        )
        parser.add_argument(
            '--skip-detail',
            action='store_true',
            help='Listing + match only; do not fetch detail pages or write to DB',
        )
        parser.add_argument(
            '--skip-no-fixture',
            action='store_true',
            help='In dry-run mode, skip sites without listing fixtures instead of failing',
        )
        parser.add_argument('--log-id', type=str, help='Optional run id for the JSON log filename')

    def handle(self, *args, **options):
        models = load_pilot_models()
        if options['model']:
            models = [options['model']]

        products = list(ClientProduct.objects.filter(model__in=models).order_by('model'))
        if not products:
            raise CommandError('No pilot products found in database. Run import_catalog first.')

        sites = CompetitorSite.objects.filter(is_active=True).order_by('name')
        if options['site']:
            sites = sites.filter(name=options['site'])
        sites = [site for site in sites if site.name in PARSERS]

        if not sites:
            raise CommandError('No active sites with parsers found.')

        skip_detail = options['skip_detail']
        log = new_run_log(dry_run=options['dry_run'])
        per_site_stats: dict[str, dict] = {}

        mode_parts = []
        if options['dry_run']:
            mode_parts.append('dry-run fixtures')
        if skip_detail:
            mode_parts.append('skip-detail')
        mode_label = ', '.join(mode_parts) if mode_parts else 'live fetch + DB write'

        self.stdout.write(
            f'Pilot pipeline: {len(products)} products x {len(sites)} sites ({mode_label})'
        )
        self.stdout.write(f'Registered parsers: {", ".join(registered_site_names())}')

        for site in sites:
            per_site_stats[site.name] = self._empty_site_stats()

            for product in products:
                if options['dry_run'] and options['skip_no_fixture'] and not has_listing_fixture(site.name):
                    self.stdout.write(f'  SKIP {product.model} @ {site.name}: no dry-run fixture')
                    continue

                per_site_stats[site.name]['fetches'] += 1
                pair_result = scrape_site_for_product(
                    site,
                    product,
                    dry_run=options['dry_run'],
                    skip_detail=skip_detail,
                    write_db=not skip_detail,
                )

                if pair_result.error:
                    per_site_stats[site.name]['failures'] += 1
                    append_entry(
                        log,
                        model=product.model,
                        site=site.name,
                        search_url=pair_result.search_url,
                        candidate_count=0,
                        candidates=[],
                        matches=[],
                        error=pair_result.error,
                        source=pair_result.source or 'live',
                    )
                    self.stdout.write(self.style.ERROR(
                        f'  FAIL {product.model} @ {site.name}: {pair_result.error}'
                    ))
                    continue

                matches = pair_result.matches
                per_site_stats[site.name]['candidates'] += pair_result.candidate_count
                per_site_stats[site.name]['matches'] += len(matches)
                if pair_result.api_cost:
                    per_site_stats[site.name]['credits'] += pair_result.api_cost

                append_entry(
                    log,
                    model=product.model,
                    site=site.name,
                    search_url=pair_result.search_url,
                    candidate_count=pair_result.candidate_count,
                    candidates=pair_result.candidates,
                    candidate_evaluations=pair_result.candidate_evaluations,
                    matches=matches,
                    api_cost=pair_result.api_cost,
                    source=pair_result.source,
                )

                detail_notes = []
                for detail_result in pair_result.detail_results:
                    if detail_result.api_cost:
                        per_site_stats[site.name]['credits'] += detail_result.api_cost
                    if detail_result.status == 'written':
                        per_site_stats[site.name]['detail_writes'] += 1
                        detail_notes.append('written')
                    elif detail_result.status == 'skipped_fresh':
                        per_site_stats[site.name]['detail_skipped'] += 1
                        detail_notes.append('skipped')
                    else:
                        per_site_stats[site.name]['detail_failures'] += 1
                        detail_notes.append('detail-fail')
                    append_detail_result(log, status=detail_result.status, api_cost=detail_result.api_cost)

                match_summary = (
                    f'{len(matches)} match(es) via {matches[0]["gate"]}' if matches else 'no match'
                )
                detail_summary = f' [{", ".join(detail_notes)}]' if detail_notes else ''
                self.stdout.write(
                    f'  {product.model} @ {site.name}: {pair_result.candidate_count} candidates, '
                    f'{match_summary}{detail_summary}'
                )

                if not options['dry_run']:
                    time.sleep(SITE_FETCH_DELAY_SECONDS.get(site.name, FETCH_DELAY_SECONDS))

        finalize_log(log)
        log_path = write_log(log, run_id=options['log_id'])
        db_counts = self._db_counts() if not skip_detail else {}
        report = {'summary': log['summary'], 'per_site': per_site_stats, 'db_counts': db_counts, 'log_file': str(log_path)}

        if not skip_detail and db_counts:
            self.stdout.write('\nSample MatchPair rows:')
            for pair in MatchPair.objects.select_related('client_product', 'competitor_site')[:5]:
                self.stdout.write(
                    f'  {pair.client_product.model} <-> {pair.competitor_site.name}: '
                    f'{pair.competitor_title[:50]} | {pair.matched_via} '
                    f'conf={pair.confidence:.2f} diff={pair.price_diff_pct:.1f}%'
                )

        self.stdout.write('\n' + json.dumps(report, indent=2, default=str))
        self.stdout.write(self.style.SUCCESS(f'\nWrote log: {log_path}'))

    def _empty_site_stats(self) -> dict:
        return {
            'fetches': 0,
            'failures': 0,
            'candidates': 0,
            'matches': 0,
            'credits': 0,
            'detail_writes': 0,
            'detail_skipped': 0,
            'detail_failures': 0,
        }

    def _db_counts(self) -> dict:
        return {
            'scraped_products': ScrapedProduct.objects.count(),
            'price_records': PriceRecord.objects.count(),
            'match_pairs': MatchPair.objects.count(),
        }
