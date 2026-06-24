from django.test import SimpleTestCase

from prices.scrapers.wayfair.urls import canonical_wayfair_url


class WayfairUrlCanonicalizationTests(SimpleTestCase):
    def test_strips_ad_tracking_params_from_pdp(self):
        url = (
            'https://www.wayfair.com/bed-bath/pdp/tempur-mattress.html'
            '?piid=111646930&auctionId=abc&trackingId={"adType":"WSP"}&adTypeId=1'
        )
        canonical = canonical_wayfair_url(url)
        self.assertEqual(
            canonical,
            'https://www.wayfair.com/bed-bath/pdp/tempur-mattress.html?piid=111646930',
        )

    def test_leaves_listing_search_urls_unchanged(self):
        url = 'https://www.wayfair.com/keyword.php?keyword=Tempur-pedic+Sofa'
        self.assertEqual(canonical_wayfair_url(url), url)

    def test_strips_pdp_without_variant_params_entirely(self):
        url = 'https://www.wayfair.com/furniture/pdp/sofa.html?auctionId=abc&refid=1'
        self.assertEqual(
            canonical_wayfair_url(url),
            'https://www.wayfair.com/furniture/pdp/sofa.html',
        )
