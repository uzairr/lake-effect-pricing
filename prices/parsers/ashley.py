from prices.parsers.generic_html import ConfiguredHtmlParser


class AshleyParser(ConfiguredHtmlParser):
    site_name = 'ashleyfurniture.com'
    base_url = 'https://www.ashleyfurniture.com'
    extra_tile_selectors = ['div.product-card', 'article[data-product-id]']
