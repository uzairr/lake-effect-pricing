from prices.parsers.generic_html import ConfiguredHtmlParser


class HomeDepotParser(ConfiguredHtmlParser):
    site_name = 'homedepot.com'
    base_url = 'https://www.homedepot.com'
    extra_tile_selectors = ['div[data-testid="product-pod"]', '.browse-search__pod']
