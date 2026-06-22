from django.contrib import admin

from .models import Alert, PriceDiff


@admin.register(PriceDiff)
class PriceDiffAdmin(admin.ModelAdmin):
    list_display = ('match_pair', 'client_price', 'competitor_price', 'diff_pct', 'recorded_at')
    list_filter = ('recorded_at',)
    search_fields = ('match_pair__client_product__sku',)


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = ('title', 'severity', 'is_resolved', 'created_at')
    list_filter = ('severity', 'is_resolved')
    search_fields = ('title', 'message')
