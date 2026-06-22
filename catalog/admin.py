from django.contrib import admin

from .models import ClientProduct


@admin.register(ClientProduct)
class ClientProductAdmin(admin.ModelAdmin):
    list_display = (
        'model',
        'short_description',
        'manufacturer',
        'collection',
        'price',
        'updated_at',
    )
    list_filter = ('manufacturer', 'collection')
    search_fields = ('model', 'upc', 'short_description', 'manufacturer')
    readonly_fields = ('created_at', 'updated_at')
