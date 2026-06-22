"""
WSGI config for pricewatch project.
"""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pricewatch.settings.local')

application = get_wsgi_application()
