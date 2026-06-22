import re
import requests
from bs4 import BeautifulSoup

URLS = {
    'homemakers': 'https://www.homemakers.com/shop/living-room/ottomans-and-poufs/ashley-altari-slate-oversized-ottoman/528015.html',
    'raymour': 'https://www.raymourflanigan.com/living-rooms/ottomans/mystic-cocktail-ottoman-213396600',
    'ashley': 'https://www.ashleyfurniture.com/p/calden_ottoman/7361114.html',
    'wayfair': 'https://www.wayfair.com/furniture/pdp/signature-design-by-ashley-mahoney-36-wide-square-cocktail-ottoman-w000131234.html',
    'homedepot': 'https://www.homedepot.com/p/Simpli-Home-Owen-36-in-Wide-Mid-Century-Modern-Square-Coffee-Table-Storage-Ottoman-in-Ebony-Tweed-Look-Fabric-Assembled-AXCOT267M-EB/315750386',
}
HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0'}

for name, url in URLS.items():
    print(f'--- {name}')
    try:
        r = requests.get(url, headers=HEADERS, timeout=25)
        soup = BeautifulSoup(r.text, 'lxml')
        h1 = soup.select_one('h1')
        title = h1.get_text(' ', strip=True) if h1 else None
        attrs = []
        for attr in ['data-pid', 'data-sku', 'data-product-id', 'data-model']:
            for el in soup.select(f'[{attr}]')[:3]:
                attrs.append(f'{attr}={el.get(attr)}')
        text = re.sub(r'\s+', ' ', soup.get_text(' ', strip=True))
        labels = []
        for pat in [
            r'(?i)model\s*#?\s*[:\-]?\s*([A-Za-z0-9\-]+)',
            r'(?i)sku\s*[:\-]?\s*([A-Za-z0-9\-]+)',
            r'(?i)item\s*:\s*([A-Za-z0-9\-]+)',
            r'(?i)manufacturer\s+part\s+number\s+([A-Za-z0-9\-]+)',
        ]:
            labels.extend(m.group(0)[:70] for m in re.finditer(pat, text))
        print('status', r.status_code, 'bytes', len(r.text))
        print('title', (title or '')[:90])
        print('attrs', attrs[:6])
        print('labels', labels[:8])
    except Exception as exc:
        print('ERR', exc)
