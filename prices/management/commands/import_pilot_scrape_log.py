from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from matching.models import MatchPair
from prices.import_log import import_pilot_scrape_log, load_pilot_scrape_log
from prices.models import PriceRecord, ScrapedProduct


class Command(BaseCommand):
    help = 'Import listing-level matches from a pilot scrape JSON log into the database'

    def add_arguments(self, parser):
        parser.add_argument(
            'log_file',
            type=str,
            help='Path to pilot_scrape_*.json log file',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Report what would be written without touching the database',
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='Write even when an existing MatchPair is still within TTL',
        )

    def handle(self, *args, **options):
        log_path = Path(options['log_file'])
        if not log_path.is_file():
            raise CommandError(f'Log file not found: {log_path}')

        log = load_pilot_scrape_log(log_path)
        entries = log.get('entries', [])
        if not entries:
            raise CommandError('Log file has no entries')

        mode = 'dry-run' if options['dry_run'] else 'import'
        self.stdout.write(
            f'{mode}: {log_path.name} ({len(entries)} entries, '
            f'{log.get("summary", {}).get("total_matches", "?")} matches in summary)'
        )

        result = import_pilot_scrape_log(log, force=options['force'], dry_run=options['dry_run'])

        self.stdout.write(self.style.SUCCESS(f'Written: {result.written}'))
        if result.skipped_fresh:
            self.stdout.write(f'Skipped (fresh): {result.skipped_fresh}')
        if result.skipped_no_matches:
            self.stdout.write(f'Skipped (no matches): {result.skipped_no_matches}')
        if result.skipped_missing_product:
            self.stdout.write(f'Skipped (missing product): {result.skipped_missing_product}')
        if result.skipped_missing_site:
            self.stdout.write(f'Skipped (missing site): {result.skipped_missing_site}')

        for message in result.errors:
            self.stdout.write(self.style.WARNING(message))

        if not options['dry_run']:
            self.stdout.write(
                f'DB counts: scraped_products={ScrapedProduct.objects.count()}, '
                f'price_records={PriceRecord.objects.count()}, '
                f'match_pairs={MatchPair.objects.count()}'
            )
