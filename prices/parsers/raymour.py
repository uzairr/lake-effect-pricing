from prices.parsers.generic_html import ConfiguredHtmlParser


class RaymourParser(ConfiguredHtmlParser):
    site_name = 'raymourflanigan.com'
    base_url = 'https://www.raymourflanigan.com'
    extra_tile_selectors = ['div.product-tile-wrapper', 'article.plp-product-card']
