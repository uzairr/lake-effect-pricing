from django.db import models


class MatchPair(models.Model):
    GATE_CHOICES = [
        ('sku', 'SKU'),
        ('fuzzy', 'Fuzzy'),
        ('semantic', 'Semantic'),
    ]

    client_product = models.ForeignKey(
        'catalog.ClientProduct',
        on_delete=models.CASCADE,
        related_name='match_pairs',
    )
    competitor_site = models.ForeignKey(
        'competitors.CompetitorSite',
        on_delete=models.CASCADE,
        related_name='match_pairs',
    )
    competitor_url = models.URLField(max_length=2000)
    competitor_title = models.CharField(max_length=500)
    competitor_price = models.DecimalField(max_digits=10, decimal_places=2)
    matched_via = models.CharField(max_length=20, choices=GATE_CHOICES)
    confidence = models.FloatField()
    price_diff = models.DecimalField(max_digits=10, decimal_places=2)
    price_diff_pct = models.FloatField()
    scraped_at = models.DateTimeField()
    ttl_expires_at = models.DateTimeField()
    is_stale = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=['client_product', 'competitor_site']),
            models.Index(fields=['matched_via']),
            models.Index(fields=['is_stale', 'ttl_expires_at']),
        ]

    def __str__(self):
        return f'{self.client_product.model} ↔ {self.competitor_site.name}'


class MatchHistory(models.Model):
    match_pair = models.ForeignKey(
        MatchPair,
        on_delete=models.CASCADE,
        related_name='history',
    )
    gate = models.CharField(max_length=20, choices=MatchPair.GATE_CHOICES)
    confidence = models.FloatField()
    details = models.JSONField(default=dict, blank=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-recorded_at']
        verbose_name_plural = 'match histories'

    def __str__(self):
        return f'{self.match_pair} via {self.gate} @ {self.confidence:.2f}'
