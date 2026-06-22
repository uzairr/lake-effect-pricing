import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from catalog.models import ClientProduct
from competitors.models import CompetitorSite
from prices.fetch import fetch_listing
from prices.parsers import get_parser


class Command(BaseCommand):
    help = 'Debug a site parser against live fetch or a saved fixture'

    def add_arguments(self, parser):
        parser.add_argument('site_name', type=str, help='Competitor site name key')
        parser.add_argument('--product-model', type=str, help='Client product model to build search query')
        parser.add_argument('--fixture', type=str, help='Path to saved HTML/JSON fixture (skips live fetch)')
        parser.add_argument('--detail-fixture', type=str, help='Optional fixture for parse_detail smoke test')

    def handle(self, *args, **options):
        site_name = options['site_name']
        try:
            site = CompetitorSite.objects.get(name=site_name)
        except CompetitorSite.DoesNotExist as exc:
            raise CommandError(f'Competitor site not found: {site_name}') from exc

        parser = get_parser(site.name)

        if options['fixture']:
            raw = Path(options['fixture']).read_text(encoding='utf-8')
            payload = json.loads(raw) if options['fixture'].endswith('.json') else raw
            source = options['fixture']
        else:
            if not options['product_model']:
                raise CommandError('Provide --product-model or --fixture')

            try:
                product = ClientProduct.objects.get(model=options['product_model'])
            except ClientProduct.DoesNotExist as exc:
                raise CommandError(f'Client product not found: {options["product_model"]}') from exc

            self.stdout.write(f'Fetching via {site.scrape_provider}...')
            result = fetch_listing(site, product)
            payload = result.payload
            source = result.search_url
            self.stdout.write(
                f'Provider={result.source} bytes={len(str(payload)):,} api_cost={result.api_cost}'
            )

        candidates = parser.parse_listing(payload)
        self.stdout.write(self.style.SUCCESS(f'\nParsed {len(candidates)} candidates from {source}'))
        self.stdout.write(json.dumps(candidates[:10], indent=2))

        if options['detail_fixture']:
            raw = Path(options['detail_fixture']).read_text(encoding='utf-8')
            detail_payload = json.loads(raw) if options['detail_fixture'].endswith('.json') else raw
            detail = parser.parse_detail(detail_payload)
            self.stdout.write('\nDetail parse sample:')
            self.stdout.write(json.dumps(detail, indent=2))

        if not candidates:
            raise CommandError('Parser returned zero candidates')
