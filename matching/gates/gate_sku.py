from matching.utils.preprocessor import sanitize_model


def normalize_sku(sku: str) -> str:
    return sku.lower().replace(' ', '').replace('-', '').replace('_', '')


def match(
    client_model: str,
    client_upc: str,
    candidate_identifiers: list[str],
    *,
    short_description: str = '',
) -> bool:
    """
    Returns True when any competitor identifier matches client model or UPC.
    Identifiers may be sku, mpn, model number, item number, asin, etc.
    """
    if not candidate_identifiers:
        return False

    repaired_model = sanitize_model(client_model, short_description)
    targets = {normalize_sku(repaired_model)}
    if client_upc:
        targets.add(normalize_sku(client_upc))

    for identifier in candidate_identifiers:
        if normalize_sku(identifier) in targets:
            return True
    return False
