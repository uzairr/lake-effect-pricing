from django.contrib import admin

from .models import PriceRecord, ScrapedProduct


class PriceRecordInline(admin.TabularInline):
    model = PriceRecord
    extra = 0
    readonly_fields = ('price', 'scraped_at', 'ttl_expires_at', 'is_stale', 'created_at')


@admin.register(ScrapedProduct)
class ScrapedProductAdmin(admin.ModelAdmin):
    list_display = ('title', 'competitor_site', 'sku', 'last_seen_at')
    list_filter = ('competitor_site',)
    search_fields = ('title', 'url', 'sku')
    inlines = [PriceRecordInline]


@admin.register(PriceRecord)
class PriceRecordAdmin(admin.ModelAdmin):
    list_display = ('scraped_product', 'price', 'scraped_at', 'is_stale')
    list_filter = ('is_stale', 'scraped_at')
    search_fields = ('scraped_product__title',)
