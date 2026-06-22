from django.core.management.base import BaseCommand, CommandError

from catalog.pilot_scope import load_pilot_models
from competitors.models import CompetitorSite
from prices.parsers import PARSERS
from prices.tasks import DEFAULT_BATCH_SIZE, enqueue_scraper_batch


class Command(BaseCommand):
    help = 'Enqueue a controlled scraper batch via Celery (default: pilot models only)'

    def add_arguments(self, parser):
        parser.add_argument('--batch-size', type=int, default=DEFAULT_BATCH_SIZE)
        parser.add_argument('--site', type=str, help='Limit to one competitor site name')
        parser.add_argument('--offset', type=int, default=0, help='Product offset for batch window')
        parser.add_argument(
            '--full-catalog',
            action='store_true',
            help='Scrape full catalog (requires explicit opt-in; NOT recommended without approval)',
        )
        parser.add_argument(
            '--sync',
            action='store_true',
            help='Run one (site, product) pair synchronously instead of enqueueing Celery tasks',
        )
        parser.add_argument('--model', type=str, help='Required with --sync: single pilot model to run')

    def handle(self, *args, **options):
        pilot_only = not options['full_catalog']
        if options['full_catalog']:
            self.stdout.write(self.style.WARNING(
                'Full catalog mode enabled. This can enqueue hundreds of thousands of tasks.'
            ))

        site_id = None
        if options['site']:
            try:
                site_id = CompetitorSite.objects.get(name=options['site']).id
            except CompetitorSite.DoesNotExist as exc:
                raise CommandError(f'Unknown site: {options["site"]}') from exc
            if options['site'] not in PARSERS:
                raise CommandError(f'No parser registered for site: {options["site"]}')

        if options['sync']:
            if not options['model']:
                raise CommandError('--sync requires --model')
            if not options['site']:
                raise CommandError('--sync requires --site')
            from catalog.models import ClientProduct
            from prices.pipeline import scrape_site_for_product as run_scrape_pipeline

            site = CompetitorSite.objects.get(id=site_id)
            product = ClientProduct.objects.get(model=options['model'])
            pair_result = run_scrape_pipeline(site, product, dry_run=False, skip_detail=False, write_db=True)
            self.stdout.write(str(pair_result))
            return

        if pilot_only:
            self.stdout.write(f'Pilot models: {len(load_pilot_models())}')

        async_result = enqueue_scraper_batch.delay(
            site_id=site_id,
            batch_size=options['batch_size'],
            pilot_only=pilot_only,
            offset=options['offset'],
        )
        payload = async_result.get(timeout=30)
        self.stdout.write(self.style.SUCCESS(f'Enqueued batch: {payload}'))
