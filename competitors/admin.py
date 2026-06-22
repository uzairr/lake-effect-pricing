from django.contrib import admin

from .models import CompetitorSite, ScrapeConfig


class ScrapeConfigInline(admin.StackedInline):
    model = ScrapeConfig
    extra = 0


@admin.register(CompetitorSite)
class CompetitorSiteAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'scrape_provider',
        'base_url',
        'render_js',
        'use_asp',
        'credits_per_req',
        'fuzzy_threshold',
        'is_active',
    )
    list_filter = ('is_active', 'scrape_provider', 'render_js', 'use_asp')
    search_fields = ('name', 'base_url')
    inlines = [ScrapeConfigInline]


@admin.register(ScrapeConfig)
class ScrapeConfigAdmin(admin.ModelAdmin):
    list_display = ('competitor_site', 'max_pages', 'updated_at')
    search_fields = ('competitor_site__name',)
