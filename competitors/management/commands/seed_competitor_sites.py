from django.core.management.base import BaseCommand

from competitors.models import CompetitorSite

PILOT_SITES = {
    'oldbrickfurniture.com',
    'sofasandsectionals.com',
    'homemakers.com',
    '1stopbedrooms.com',
    'raymourflanigan.com',
    'ashleyfurniture.com',
    'homedepot.com',
    'wayfair.com',
    'amazon.com',
}

SITE_DEFINITIONS = [
    {
        'name': 'oldbrickfurniture.com',
        'base_url': 'https://www.oldbrickfurniture.com',
        'search_url_tmpl': 'https://www.oldbrickfurniture.com/search?q={query}',
        'scrape_provider': 'scrapfly',
        'render_js': True,
        'use_asp': True,
        'credits_per_req': 30,
    },
    {
        'name': 'sofasandsectionals.com',
        'base_url': 'https://www.sofasandsectionals.com',
        'search_url_tmpl': 'https://www.sofasandsectionals.com/search?type=product&q={query}',
        'scrape_provider': 'requests',
        'render_js': False,
        'use_asp': False,
        'credits_per_req': 0,
    },
    {
        'name': 'homemakers.com',
        'base_url': 'https://www.homemakers.com',
        'search_url_tmpl': 'https://www.homemakers.com/search?q={query}',
        'scrape_provider': 'scrapfly',
        'render_js': False,
        'use_asp': True,
        'credits_per_req': 5,
    },
    {
        'name': '1stopbedrooms.com',
        'base_url': 'https://www.1stopbedrooms.com',
        'search_url_tmpl': 'https://www.1stopbedrooms.com/catalogsearch/result/?q={query}',
        'scrape_provider': 'scrapfly',
        'render_js': True,
        'use_asp': True,
        'credits_per_req': 10,
    },
    {
        'name': 'raymourflanigan.com',
        'base_url': 'https://www.raymourflanigan.com',
        'search_url_tmpl': 'https://www.raymourflanigan.com/search?term={query}',
        'scrape_provider': 'scrapfly',
        'render_js': True,
        'use_asp': True,
        'credits_per_req': 10,
    },
    {
        'name': 'ashleyfurniture.com',
        'base_url': 'https://www.ashleyfurniture.com',
        # NOTE: `/search/` returns a SvelteKit 404 shell; use `/search` (no trailing slash).
        'search_url_tmpl': 'https://www.ashleyfurniture.com/search?q={query}',
        'scrape_provider': 'scrapfly',
        'render_js': True,
        'use_asp': True,
        'credits_per_req': 10,
    },
    {
        'name': 'homedepot.com',
        'base_url': 'https://www.homedepot.com',
        'search_url_tmpl': 'https://www.homedepot.com/s/{query}',
        'scrape_provider': 'scrapfly',
        'render_js': True,
        'use_asp': True,
        'credits_per_req': 10,
    },
    {
        'name': 'wayfair.com',
        'base_url': 'https://www.wayfair.com',
        'search_url_tmpl': 'https://www.wayfair.com/keyword.php?keyword={query}',
        'scrape_provider': 'scrapfly',
        'render_js': True,
        'use_asp': True,
        'credits_per_req': 10,
        # Wayfair titles use heavy marketing language; lower semantic cutoff than default.
        'fuzzy_threshold': 72,
    },
    {
        'name': 'amazon.com',
        'base_url': 'https://www.amazon.com',
        'search_url_tmpl': '',
        'scrape_provider': 'serpapi',
        'render_js': False,
        'use_asp': False,
        'credits_per_req': 0,
    },
]


class Command(BaseCommand):
    help = 'Seed competitor site registry from architecture config matrix'

    def add_arguments(self, parser):
        parser.add_argument(
            '--activate-pilot-only',
            action='store_true',
            help='Set is_active=True only for the 9 pilot sites (default: activate all 9)',
        )
        parser.add_argument(
            '--deactivate-all',
            action='store_true',
            help='Set is_active=False for every site',
        )

    def handle(self, *args, **options):
        created = 0
        updated = 0

        for site_data in SITE_DEFINITIONS:
            if options['deactivate_all']:
                is_active = False
            elif options['activate_pilot_only']:
                is_active = site_data['name'] in PILOT_SITES
            else:
                is_active = site_data['name'] in PILOT_SITES

            defaults = {
                **site_data,
                'fuzzy_threshold': site_data.get('fuzzy_threshold', 82),
                'is_active': is_active,
            }

            _, was_created = CompetitorSite.objects.update_or_create(
                name=site_data['name'],
                defaults=defaults,
            )
            if was_created:
                created += 1
            else:
                updated += 1

        active_sites = CompetitorSite.objects.filter(is_active=True).order_by('name')
        self.stdout.write(self.style.SUCCESS(
            f'Seeded {len(SITE_DEFINITIONS)} sites ({created} created, {updated} updated)'
        ))
        self.stdout.write('Active pilot sites:')
        for site in active_sites:
            self.stdout.write(
                f'  - {site.name} provider={site.scrape_provider} '
                f'credits={site.credits_per_req} js={site.render_js} asp={site.use_asp}'
            )
