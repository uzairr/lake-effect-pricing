import json
import re
from pathlib import Path

html = Path('prices/fixtures/sample_listing_sofas.html').read_text(encoding='utf-8')
print('__NEXT_DATA__', '__NEXT_DATA__' in html)
match = re.search(
    r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
    html,
    re.DOTALL,
)
if match:
    data = json.loads(match.group(1))
    print('top keys', list(data.keys()))

for pattern in ['product-card', 'ProductCard', 'search-results', '"price"', '"handle"', 'product-grid']:
    print(pattern, html.count(pattern))

# find first product link
links = re.findall(r'href="(/products/[^"]+)"', html)
print('product links', len(links), links[:3])
