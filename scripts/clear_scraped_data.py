"""One-off script: clear scraped products, prices, matches, and derived intelligence."""
import os
import sys

import django

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "pricewatch.settings.local")
django.setup()

from intelligence.models import Alert, PriceDiff
from matching.models import MatchHistory, MatchPair
from prices.models import PriceRecord, ScrapedProduct

MODELS = [
    ("MatchHistory", MatchHistory),
    ("PriceDiff", PriceDiff),
    ("Alert", Alert),
    ("MatchPair", MatchPair),
    ("PriceRecord", PriceRecord),
    ("ScrapedProduct", ScrapedProduct),
]

print("Before:")
for name, model in MODELS:
    print(f"  {name}: {model.objects.count()}")

for name, model in MODELS:
    deleted, _ = model.objects.all().delete()
    print(f"Deleted {name}: {deleted}")

print("After:")
for name, model in MODELS:
    print(f"  {name}: {model.objects.count()}")
