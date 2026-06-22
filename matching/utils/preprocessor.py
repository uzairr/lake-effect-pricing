import re

FILLER_WORDS = {'by', 'the', 'collection', 'series', 'set', 'piece', 'with', 'and', 'in'}

FINISH_TOKENS = {
    'walnut', 'espresso', 'oak', 'cherry', 'white', 'black', 'grey', 'gray',
    'brown', 'beige', 'ivory', 'natural', 'rustic', 'charcoal',
}

PRODUCT_CATEGORY_STOPWORDS = frozenset({
    'mattress', 'bed', 'beds', 'bedding',
})

MATTRESS_SIZE_PHRASES = (
    r'\btwin\s+xl\b',
    r'\bsplit\s+cal(?:ifornia)?\s+king\b',
    r'\bcal(?:ifornia)?\s+king\b',
    r'\btwin\b',
    r'\bqueen\b',
    r'\bking\b',
    r'\bfull\b',
    r'\bsplit\b',
    r'\bxl\b',
)

BRAND_PATTERN = re.compile(
    r'\b(ashley|signature design|benchcraft|coaster|homelegance)\b',
    re.IGNORECASE,
)

NUMERIC_ONLY_MODEL_RE = re.compile(r'^\d{8,}$')

URL_SLUG_NOISE_TOKENS = frozenset({
    'html', 'pdp', 'www', 'wayfair', 'com', 'http', 'https',
    'furniture', 'bed', 'bath', 'keyword', 'php',
})

URL_KNOWN_MANUFACTURERS = {
    'tempur-pedic': 'Tempur-pedic',
    'signature-design-by-ashley': 'Signature Design by Ashley',
    'birch-lane': 'Birch Lane',
}

# Excel turns values like "1934-1" into "1934-01-01 0:00:00" when the CSV is opened/saved.
EXCEL_DATETIME_MODEL_RE = re.compile(
    r'^\d{3,4}-\d{1,2}-\d{1,2}\s+0:00:00$',
)

# Recover the real model from the start of Short Description, e.g. "1934-1 Fairview..." or "2580-04 Ritzy..."
DESCRIPTION_MODEL_PREFIX_RE = re.compile(
    r'^(\d+(?:-\d+)+|\d{6,8})\b',
)


def sanitize_model(model: str, short_description: str = '') -> str:
    """
    Normalize a catalog model number for storage, matching, and embeddings.
    Repairs Excel date corruption using the short description when possible.
    """
    raw = (model or '').strip()
    if not raw:
        return raw

    if EXCEL_DATETIME_MODEL_RE.match(raw):
        description = (short_description or '').strip()
        match = DESCRIPTION_MODEL_PREFIX_RE.match(description)
        if match:
            return match.group(1)[:100]

    cleaned = re.sub(r'\s+0:00:00$', '', raw).strip()
    return cleaned[:100]


def is_broken_model(model: str) -> bool:
    """True when the model still looks like an Excel datetime artifact."""
    return bool(EXCEL_DATETIME_MODEL_RE.match((model or '').strip()))


def should_include_model_in_embedding(model: str) -> bool:
    """Skip opaque numeric SKUs that never appear on competitor listings."""
    cleaned = sanitize_model(model)
    if not cleaned or is_broken_model(cleaned):
        return False
    return not NUMERIC_ONLY_MODEL_RE.match(cleaned)


def strip_size_tokens(text: str) -> str:
    """Remove mattress size phrases so listing titles match across size variants."""
    normalized = text
    for pattern in MATTRESS_SIZE_PHRASES:
        normalized = re.sub(pattern, ' ', normalized, flags=re.IGNORECASE)
    return re.sub(r'\s+', ' ', normalized).strip()


def strip_category_stopwords(text: str) -> str:
    tokens = [token for token in text.split() if token not in PRODUCT_CATEGORY_STOPWORDS]
    return ' '.join(tokens)


def clean_title(title: str) -> str:
    """
    Normalize product text for semantic matching.
    Removes brand suffixes, finish/color tokens, punctuation, and filler words.
    """
    t = title.lower()
    t = BRAND_PATTERN.sub('', t)
    t = re.sub(r'[^a-z0-9\s]', ' ', t)
    tokens = [word for word in t.split() if word not in FILLER_WORDS and word not in FINISH_TOKENS]
    return ' '.join(tokens).strip()


def extract_url_slug_tokens(url: str) -> list[str]:
    """Turn a Wayfair PDP slug into searchable tokens."""
    if not url:
        return []

    lowered = url.lower().split('?', 1)[0]
    slug = lowered.rstrip('/').rsplit('/', 1)[-1]
    if slug.endswith('.html'):
        slug = slug[:-5]

    tokens: list[str] = []
    for part in slug.split('-'):
        part = part.strip()
        if len(part) < 2 or part in URL_SLUG_NOISE_TOKENS:
            continue
        if re.fullmatch(r'[a-z]{0,4}\d{3,}', part):
            continue
        if re.fullmatch(r'w\d{6,}', part):
            continue
        tokens.append(part)
    return tokens


def infer_manufacturer_from_url(url: str) -> str:
    if not url:
        return ''

    lowered = url.lower()
    for slug_prefix, manufacturer in URL_KNOWN_MANUFACTURERS.items():
        if f'/{slug_prefix}-' in lowered or f'/{slug_prefix}/' in lowered:
            return manufacturer

    slug_tokens = extract_url_slug_tokens(url)
    if slug_tokens and slug_tokens[0] == 'flexsteel':
        return 'Flexsteel'
    if len(slug_tokens) >= 2 and slug_tokens[0] == 'tempur' and slug_tokens[1] == 'pedic':
        return 'Tempur-pedic'
    return ''


def embedding_text(
    manufacturer: str,
    model: str,
    short_description: str,
    *,
    collection: str = '',
    color: str = '',
) -> str:
    """
    Build sanitized text for client-product semantic matching.
    Includes manufacturer, description, collection, and color.
    Skips opaque numeric models and mattress size tokens.
    """
    parts: list[str] = []
    if manufacturer:
        parts.append(manufacturer)

    cleaned_model = sanitize_model(model, short_description)
    if should_include_model_in_embedding(cleaned_model):
        parts.append(cleaned_model)

    if short_description:
        parts.append(strip_size_tokens(short_description))

    if collection:
        parts.append(collection)

    if color:
        parts.append(color)

    return clean_title(' '.join(parts))


def candidate_embedding_text(
    title: str,
    identifiers: list[str] | None = None,
    *,
    manufacturer: str = '',
    color: str = '',
    collection: str = '',
    url: str = '',
) -> str:
    """Build sanitized text for embedding a scraped competitor candidate."""
    resolved_manufacturer = manufacturer or infer_manufacturer_from_url(url)
    parts: list[str] = []
    if resolved_manufacturer:
        parts.append(resolved_manufacturer)
    if identifiers:
        parts.extend(identifiers)
    if title:
        parts.append(title)
    if collection:
        parts.append(collection)
    if color:
        parts.append(color)
    if url:
        parts.extend(extract_url_slug_tokens(url))

    normalized = clean_title(' '.join(parts))
    deduped: list[str] = []
    seen: set[str] = set()
    for token in normalized.split():
        if token not in seen:
            seen.add(token)
            deduped.append(token)
    return strip_category_stopwords(' '.join(deduped))
