from django.db import models


class PriceDiff(models.Model):
    match_pair = models.ForeignKey(
        'matching.MatchPair',
        on_delete=models.CASCADE,
        related_name='price_diffs',
    )
    client_price = models.DecimalField(max_digits=10, decimal_places=2)
    competitor_price = models.DecimalField(max_digits=10, decimal_places=2)
    diff_amount = models.DecimalField(max_digits=10, decimal_places=2)
    diff_pct = models.FloatField()
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-recorded_at']
        indexes = [
            models.Index(fields=['recorded_at']),
            models.Index(fields=['diff_pct']),
        ]

    def __str__(self):
        return f'{self.match_pair} diff {self.diff_pct:.1f}%'


class Alert(models.Model):
    SEVERITY_CHOICES = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
    ]

    match_pair = models.ForeignKey(
        'matching.MatchPair',
        on_delete=models.CASCADE,
        related_name='alerts',
        null=True,
        blank=True,
    )
    title = models.CharField(max_length=300)
    message = models.TextField()
    severity = models.CharField(max_length=10, choices=SEVERITY_CHOICES, default='medium')
    is_resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title
