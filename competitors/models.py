from django.db import models


class CompetitorSite(models.Model):
    SCRAPE_PROVIDER_CHOICES = [
        ('scrapfly', 'Scrapfly'),
        ('serpapi', 'SerpAPI'),
        ('requests', 'Direct (no API)'),
    ]

    name = models.CharField(max_length=200)
    base_url = models.URLField()
    search_url_tmpl = models.CharField(max_length=500, blank=True)
    scrape_provider = models.CharField(
        max_length=20,
        choices=SCRAPE_PROVIDER_CHOICES,
        default='scrapfly',
    )
    render_js = models.BooleanField(default=False)
    use_asp = models.BooleanField(default=False)
    credits_per_req = models.IntegerField(default=1)
    fuzzy_threshold = models.PositiveSmallIntegerField(default=82)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    def build_search_url(self, query: str) -> str:
        if not self.search_url_tmpl:
            raise ValueError(f'No search URL template configured for {self.name}')
        return self.search_url_tmpl.format(query=query)


class ScrapeConfig(models.Model):
    competitor_site = models.OneToOneField(
        CompetitorSite,
        on_delete=models.CASCADE,
        related_name='scrape_config',
    )
    product_selector = models.CharField(max_length=500, blank=True)
    title_selector = models.CharField(max_length=500, blank=True)
    price_selector = models.CharField(max_length=500, blank=True)
    url_selector = models.CharField(max_length=500, blank=True)
    pagination_param = models.CharField(max_length=100, blank=True)
    max_pages = models.PositiveIntegerField(default=1)
    extra_config = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Config for {self.competitor_site.name}'
