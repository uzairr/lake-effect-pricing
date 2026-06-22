from prices.parsers.identifiers import enrich_candidate
from prices.parsers.utils import parse_price_text

MAX_CANDIDATES = 50


class AmazonParser:
    """SerpAPI JSON parser for amazon.com (not HTML)."""

    site_name = 'amazon.com'

    def parse_listing(self, data: str | dict) -> list[dict]:
        if isinstance(data, str):
            import json
            data = json.loads(data)
        candidates = []
        for item in data.get('organic_results', [])[:MAX_CANDIDATES]:
            candidate = self._parse_search_item(item)
            if candidate:
                candidates.append(candidate)
        return candidates

    def _parse_search_item(self, item: dict) -> dict | None:
        title = item.get('title', '').strip()
        if not title:
            return None
        price = self._extract_price(item)
        if price is None:
            return None
        url = item.get('link') or item.get('url', '')
        if not url:
            return None
        asin = item.get('asin')
        model_number = item.get('model_number') or item.get('model')
        return enrich_candidate({
            'title': title,
            'price': price,
            'url': url,
            'sku': model_number or asin,
            'asin': asin,
            'model_number': model_number,
        })

    def parse_detail(self, data: str | dict) -> dict:
        if isinstance(data, str):
            import json
            data = json.loads(data)
        root = data
        product = root.get('product_results') or root
        product_details = root.get('product_details') if isinstance(root.get('product_details'), dict) else {}
        title = product.get('title', '')
        price = self._extract_price(product) or 0.0
        asin = product.get('asin')
        model_numbers = self._extract_model_numbers(product, product_details)
        model_number = model_numbers[0] if model_numbers else None
        url = product.get('link') or (f'https://www.amazon.com/dp/{asin}' if asin else '')
        images = []
        main_image = product.get('main_image') or product.get('image')
        if main_image:
            images = [main_image] if isinstance(main_image, str) else list(main_image)
        description = product.get('description', '') or ''
        if isinstance(description, list):
            description = '\n'.join(str(part) for part in description)
        availability = product.get('availability', '') or ''
        # Note: this is a detail payload; listing identifiers may be incomplete.
        # We still extract model numbers so pipeline can optionally re-match.
        # For Amazon, keep sku=ASIN (model number goes into identifiers).
        enriched = enrich_candidate({
            'title': title,
            'price': float(price),
            'url': url,
            'sku': asin,
            'asin': asin,
            'model_number': model_number,
            'model_numbers': model_numbers,
            'description': description,
            'availability': availability,
            'images': images,
        })
        enriched['sku'] = asin
        return enriched

    def _extract_price(self, item: dict) -> float | None:
        price_block = item.get('price')
        if isinstance(price_block, dict):
            raw = price_block.get('value') or price_block.get('raw')
            return parse_price_text(str(raw)) if raw is not None else None
        if price_block is not None:
            return parse_price_text(str(price_block))
        extracted = item.get('extracted_price')
        if extracted is not None:
            return parse_price_text(str(extracted))
        return None

    def _extract_model_numbers(self, product: dict, product_details: dict | None = None) -> list[str]:
        """
        SerpAPI amazon_product payloads often include model number under
        top-level sections like product_details (e.g. 'model_number'),
        and sometimes product_information.
        """
        model_numbers: list[str] = []

        if isinstance(product_details, dict):
            # Common SerpAPI shape (observed): payload['product_details']['model_number']
            direct = product_details.get('model_number') or product_details.get('model')
            if direct:
                model_numbers.append(str(direct).strip())
            # Also scan for other model-like keys
            for key, value in product_details.items():
                if value is None:
                    continue
                key_norm = str(key).strip().lower()
                if 'model' not in key_norm:
                    continue
                raw = str(value).strip()
                if raw:
                    model_numbers.append(raw)

        info = product.get('product_information')
        if isinstance(info, dict):
            for key, value in info.items():
                if value is None:
                    continue
                key_norm = str(key).strip().lower()
                if 'model' not in key_norm:
                    continue
                raw = str(value).strip()
                if raw:
                    model_numbers.append(raw)

        # De-dupe while keeping order
        seen: set[str] = set()
        deduped: list[str] = []
        for mn in model_numbers:
            if mn not in seen:
                seen.add(mn)
                deduped.append(mn)
        return deduped
