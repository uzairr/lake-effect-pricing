from urllib.parse import quote_plus

from catalog.models import ClientProduct


def build_query(product: ClientProduct) -> str:
    """Build a URL-encoded search query from client product fields."""
    parts = [product.manufacturer, product.short_description]
    text = ' '.join(part for part in parts if part)
    return quote_plus(text)
