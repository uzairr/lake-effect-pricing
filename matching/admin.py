from django.contrib import admin

from .models import MatchHistory, MatchPair


class MatchHistoryInline(admin.TabularInline):
    model = MatchHistory
    extra = 0
    readonly_fields = ('gate', 'confidence', 'details', 'recorded_at')


@admin.register(MatchPair)
class MatchPairAdmin(admin.ModelAdmin):
    list_display = (
        'client_product',
        'competitor_site',
        'matched_via',
        'confidence',
        'competitor_price',
        'price_diff_pct',
        'is_stale',
    )
    list_filter = ('matched_via', 'competitor_site', 'is_stale')
    search_fields = ('client_product__sku', 'competitor_title', 'competitor_url')
    readonly_fields = ('created_at', 'updated_at')
    inlines = [MatchHistoryInline]


@admin.register(MatchHistory)
class MatchHistoryAdmin(admin.ModelAdmin):
    list_display = ('match_pair', 'gate', 'confidence', 'recorded_at')
    list_filter = ('gate',)
