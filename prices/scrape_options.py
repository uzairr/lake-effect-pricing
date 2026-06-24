"""Per-site Scrapfly options beyond CompetitorSite.render_js / use_asp."""

SITE_SCRAPE_OPTIONS: dict[str, dict] = {
    'oldbrickfurniture.com': {
        'rendering_wait': 8000,
        'auto_scroll': True,
    },
    'homemakers.com': {
        'rendering_wait': 3000,
    },
    '1stopbedrooms.com': {
        'rendering_wait': 15000,
        'auto_scroll': True,
    },
    'homedepot.com': {
        'rendering_wait': 5000,
        'auto_scroll': True,
    },
    'ashleyfurniture.com': {
        'rendering_wait': 5000,
        'auto_scroll': True,
    },
    'raymourflanigan.com': {
        'rendering_wait': 5000,
        'auto_scroll': True,
    },
    'wayfair.com': {
        # Milliseconds — page load wait after navigation (Cloud Browser + Playwright).
        'rendering_wait': 8000,
        'auto_scroll': True,
    },
}
