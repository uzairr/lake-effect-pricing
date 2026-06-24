from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from matching.models import MatchPair
from prices.models import PriceRecord, ScrapedProduct

DEFAULT_TTL_HOURS = 24
URL_MAX_LENGTH = 2000


def _storage_url(site, url: str) -> str:
    """Normalize competitor URLs before persistence."""
    cleaned = (url or '').strip()
    if not cleaned:
        return cleaned
    if getattr(site, 'name', '') == 'wayfair.com' or 'wayfair.com' in cleaned.lower():
        from prices.scrapers.wayfair.urls import canonical_wayfair_url

        cleaned = canonical_wayfair_url(cleaned)
    return cleaned[:URL_MAX_LENGTH]


def match_is_fresh(client_product, site, competitor_url: str) -> bool:
    """Return True when an existing MatchPair is still within TTL."""
    try:
        pair = MatchPair.objects.get(
            client_product=client_product,
            competitor_site=site,
            competitor_url=competitor_url,
        )
    except MatchPair.DoesNotExist:
        return False
    return not pair.is_stale and pair.ttl_expires_at > timezone.now()


def write_match(
    client_product,
    site,
    detail: dict,
    match: dict,
    *,
    scraped_at=None,
) -> MatchPair:
    """
    Persist a confirmed match to the database.
    Creates or updates ScrapedProduct and MatchPair; appends a PriceRecord snapshot.
    """
    now = scraped_at or timezone.now()
    ttl = now + timedelta(hours=DEFAULT_TTL_HOURS)

    url = _storage_url(site, detail['url'])
    if not url:
        raise ValueError('detail dict must include a url')

    scraped, _ = ScrapedProduct.objects.update_or_create(
        competitor_site=site,
        url=url,
        defaults={
            'title': detail['title'],
            'sku': detail.get('sku') or '',
        },
    )

    competitor_price = Decimal(str(detail['price']))
    PriceRecord.objects.create(
        scraped_product=scraped,
        price=competitor_price,
        scraped_at=now,
        ttl_expires_at=ttl,
    )

    client_price = Decimal(str(client_product.price))
    diff = competitor_price - client_price
    diff_pct = float(diff / client_price * 100) if client_price else 0.0

    pair, _ = MatchPair.objects.update_or_create(
        client_product=client_product,
        competitor_site=site,
        competitor_url=url,
        defaults={
            'competitor_title': detail['title'],
            'competitor_price': competitor_price,
            'matched_via': match['gate'],
            'confidence': match['confidence'],
            'price_diff': diff,
            'price_diff_pct': diff_pct,
            'scraped_at': now,
            'ttl_expires_at': ttl,
            'is_stale': False,
        },
    )
    return pair
