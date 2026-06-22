import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pricewatch.settings.local')

import django
django.setup()

from django.conf import settings
from scrapfly import ScrapeConfig, ScrapflyClient

client = ScrapflyClient(key=settings.SCRAPFLY_API_KEY)
urls = [
    'https://www.oldbrickfurniture.com/search?q=Lyndeboro',
    'https://www.oldbrickfurniture.com/shop-living-room-furniture/sofa-couch',
    'https://www.oldbrickfurniture.com/search?q=sofa',
]
for url in urls:
    config = ScrapeConfig(
        url=url,
        render_js=True,
        asp=True,
        country='US',
        retry=False,
        rendering_wait=8000,
        auto_scroll=True,
    )
    result = client.scrape(config)
    html = result.content or ''
    print(url, 'len', len(html), 'cost', result.cost)
    print('  productCard', html.count('productCard'))
    print('  catalogProduct', html.count('catalogProduct'))
    print('  shop-product', html.count('shop-product'))
    if 'productCard' in html or 'catalogProductItem' in html or 'product-card' in html:
        out = PROJECT_ROOT / 'prices' / 'fixtures' / 'sample_listing_old_brick.html'
        out.write_text(html, encoding='utf-8')
        print('  saved', out)
        break
