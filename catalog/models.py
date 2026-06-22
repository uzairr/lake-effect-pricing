from pgvector.django import VectorField
from django.db import models


class ClientProduct(models.Model):
    """Client catalog row — field names match the import CSV columns."""

    manufacturer = models.CharField(max_length=200)
    model = models.CharField(max_length=100, unique=True)
    short_description = models.CharField(max_length=500)
    color = models.CharField(max_length=200, blank=True)
    map = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    collection = models.CharField(max_length=200, blank=True)
    upc = models.CharField(max_length=100, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    embedding = VectorField(dimensions=384, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=['model']),
            models.Index(fields=['upc']),
        ]

    def __str__(self):
        return f'{self.model} — {self.short_description}'
