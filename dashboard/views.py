from __future__ import annotations

from django.core.paginator import Paginator
from django.db.models import OuterRef, Subquery
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone

from competitors.models import CompetitorSite
from matching.models import MatchPair
from prices.models import PriceRecord, ScrapedProduct


def health_check(request):
    return JsonResponse({'status': 'ok', 'service': 'pricewatch'})


def _diff_tone_class(diff_pct: float | None) -> str:
    """Subtle traffic-light tone for price diffs (absolute percent)."""
    if diff_pct is None:
        return 'tone-neutral'
    pct = abs(float(diff_pct))
    if pct <= 5:
        return 'tone-good'
    if pct <= 15:
        return 'tone-warn'
    return 'tone-bad'


def _match_status_class(*, has_match: bool, is_fresh: bool) -> str:
    if not has_match:
        return 'status-unmatched'
    return 'status-fresh' if is_fresh else 'status-stale'


def scraped_products(request):
    """
    UI for browsing scraped products and their match status.

    Filters (querystring):
    - site: CompetitorSite id
    - provider: CompetitorSite.scrape_provider
    - matched_only: 1/0
    - gate: MatchPair.matched_via (sku|fuzzy|semantic)
    """
    site_id = request.GET.get('site') or ''
    provider = request.GET.get('provider') or ''
    matched_only = request.GET.get('matched_only') in {'1', 'true', 'True', 'yes', 'on'}
    gate = request.GET.get('gate') or ''

    now = timezone.now()

    sites_qs = CompetitorSite.objects.order_by('name')
    providers = list(CompetitorSite.SCRAPE_PROVIDER_CHOICES)
    gates = list(MatchPair.GATE_CHOICES)

    qs = ScrapedProduct.objects.select_related('competitor_site')

    if site_id:
        qs = qs.filter(competitor_site_id=site_id)
    if provider:
        qs = qs.filter(competitor_site__scrape_provider=provider)

    latest_price_subq = (
        PriceRecord.objects.filter(scraped_product=OuterRef('pk'))
        .order_by('-scraped_at')
        .values('price')[:1]
    )
    latest_scraped_at_subq = (
        PriceRecord.objects.filter(scraped_product=OuterRef('pk'))
        .order_by('-scraped_at')
        .values('scraped_at')[:1]
    )

    match_qs = (
        MatchPair.objects.filter(
            competitor_site=OuterRef('competitor_site'),
            competitor_url=OuterRef('url'),
        )
        .order_by('-updated_at')
    )

    qs = qs.annotate(
        latest_price=Subquery(latest_price_subq),
        latest_price_scraped_at=Subquery(latest_scraped_at_subq),
        match_id=Subquery(match_qs.values('id')[:1]),
        match_gate=Subquery(match_qs.values('matched_via')[:1]),
        match_confidence=Subquery(match_qs.values('confidence')[:1]),
        match_client_model=Subquery(match_qs.values('client_product__model')[:1]),
        match_client_price=Subquery(match_qs.values('client_product__price')[:1]),
        match_competitor_price=Subquery(match_qs.values('competitor_price')[:1]),
        match_diff_pct=Subquery(match_qs.values('price_diff_pct')[:1]),
        match_is_stale=Coalesce(Subquery(match_qs.values('is_stale')[:1]), False),
        match_ttl_expires_at=Subquery(match_qs.values('ttl_expires_at')[:1]),
    )

    if gate:
        qs = qs.filter(match_gate=gate)
    if matched_only:
        qs = qs.filter(match_id__isnull=False)

    # Prefer most-recent activity; fall back to last_seen_at.
    qs = qs.order_by('-last_seen_at')

    page_size = max(10, min(int(request.GET.get('page_size') or 50), 200))
    paginator = Paginator(qs, page_size)
    page_obj = paginator.get_page(request.GET.get('page') or 1)

    rows: list[dict] = []
    for sp in page_obj.object_list:
        ttl = getattr(sp, 'match_ttl_expires_at', None)
        is_match_fresh = bool(getattr(sp, 'match_id', None)) and not bool(
            getattr(sp, 'match_is_stale', False)
        ) and (ttl is None or ttl > now)

        diff_pct = getattr(sp, 'match_diff_pct', None)
        rows.append(
            {
                'id': sp.id,
                'site_name': sp.competitor_site.name,
                'site_provider': sp.competitor_site.scrape_provider,
                'title': sp.title,
                'url': sp.url,
                'sku': sp.sku,
                'last_seen_at': sp.last_seen_at,
                'latest_price': getattr(sp, 'latest_price', None),
                'latest_price_scraped_at': getattr(sp, 'latest_price_scraped_at', None),
                'match_id': getattr(sp, 'match_id', None),
                'match_gate': getattr(sp, 'match_gate', None),
                'match_confidence': getattr(sp, 'match_confidence', None),
                'match_client_model': getattr(sp, 'match_client_model', None),
                'match_client_price': getattr(sp, 'match_client_price', None),
                'match_competitor_price': getattr(sp, 'match_competitor_price', None),
                'match_diff_pct': diff_pct,
                'match_diff_tone': _diff_tone_class(diff_pct),
                'match_status_class': _match_status_class(
                    has_match=bool(getattr(sp, 'match_id', None)),
                    is_fresh=is_match_fresh,
                ),
                'match_is_fresh': is_match_fresh,
                'match_ttl_expires_at': ttl,
            }
        )

    context = {
        'rows': rows,
        'sites': sites_qs,
        'providers': providers,
        'gates': gates,
        'page_obj': page_obj,
        'filters': {
            'site': str(site_id),
            'provider': provider,
            'matched_only': matched_only,
            'gate': gate,
            'page_size': page_size,
        },
        'now': now,
        # Display hint for the thresholds currently hardcoded above.
        'diff_thresholds': {
            'green_max_pct': 5,
            'yellow_max_pct': 15,
        },
    }
    return render(request, 'dashboard/scraped_products.html', context)
