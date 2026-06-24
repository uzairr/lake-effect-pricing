from django.db import models


class ScrapedProduct(models.Model):
    competitor_site = models.ForeignKey(
        'competitors.CompetitorSite',
        on_delete=models.CASCADE,
        related_name='scraped_products',
    )
    url = models.URLField(max_length=2000)
    title = models.CharField(max_length=500)
    sku = models.CharField(max_length=100, blank=True)
    raw_html_hash = models.CharField(max_length=64, blank=True)
    first_seen_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [('competitor_site', 'url')]
        indexes = [
            models.Index(fields=['competitor_site', 'last_seen_at']),
        ]

    def __str__(self):
        return f'{self.competitor_site.name}: {self.title}'


class PriceRecord(models.Model):
    scraped_product = models.ForeignKey(
        ScrapedProduct,
        on_delete=models.CASCADE,
        related_name='price_records',
    )
    price = models.DecimalField(max_digits=10, decimal_places=2)
    scraped_at = models.DateTimeField()
    ttl_expires_at = models.DateTimeField()
    is_stale = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-scraped_at']
        indexes = [
            models.Index(fields=['scraped_at']),
            models.Index(fields=['ttl_expires_at', 'is_stale']),
        ]

    def __str__(self):
        return f'{self.scraped_product.title} @ {self.price}'
