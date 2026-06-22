from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from competitors.models import CompetitorSite
from prices.scrapfly_client import fetch_page_result

PILOT_SITE_NAMES = [
    'oldbrickfurniture.com',
    'homemakers.com',
]
TEST_QUERY = 'sofa'
SCRAPFLY_PLACEHOLDER = 'your-scrapfly-api-key-here'


class Command(BaseCommand):
    help = 'Smoke-test Scrapfly fetches for active pilot competitor sites'

    def add_arguments(self, parser):
        parser.add_argument(
            '--site',
            type=str,
            help='Test a single site by name (default: all pilot sites)',
        )

    def handle(self, *args, **options):
        api_key = settings.SCRAPFLY_API_KEY
        if not api_key or api_key == SCRAPFLY_PLACEHOLDER:
            raise CommandError(
                'SCRAPFLY_API_KEY is not configured. Set it in .env before running this test.'
            )

        site_names = [options['site']] if options['site'] else PILOT_SITE_NAMES
        sites = CompetitorSite.objects.filter(
            name__in=site_names,
            scrape_provider='scrapfly',
        ).order_by('name')

        if not sites.exists():
            raise CommandError('No matching Scrapfly competitor sites found. Run seed_competitor_sites first.')

        total_cost = 0
        failures = 0

        self.stdout.write('Scrapfly pilot smoke test')
        self.stdout.write('=' * 60)

        for site in sites:
            url = site.build_search_url(TEST_QUERY)
            self.stdout.write(f'\nSite: {site.name}')
            self.stdout.write(f'URL:  {url}')

            try:
                result = fetch_page_result(
                    url,
                    render_js=site.render_js,
                    use_asp=site.use_asp,
                )
            except Exception as exc:
                failures += 1
                self.stderr.write(self.style.ERROR(f'  FAIL: {exc}'))
                continue

            content_len = len(result.content)
            api_cost = result.api_cost or 0
            total_cost += api_cost

            if content_len == 0:
                failures += 1
                self.stderr.write(self.style.ERROR('  FAIL: empty HTML response'))
                continue

            self.stdout.write(self.style.SUCCESS('  PASS'))
            self.stdout.write(f'  status_code:   {result.status_code}')
            self.stdout.write(f'  content_bytes: {content_len:,}')
            self.stdout.write(f'  api_cost:      {api_cost}')

        self.stdout.write('\n' + '=' * 60)
        self.stdout.write(f'Total Scrapfly credits used: {total_cost}')

        if failures:
            raise CommandError(f'{failures} pilot site fetch(es) failed')

        self.stdout.write(self.style.SUCCESS('All pilot Scrapfly smoke tests passed.'))
