from catalog.models import ClientProduct
from matching.gates import gate_semantic, gate_sku
from matching.utils.candidate import all_identifiers

PRICE_TOLERANCE = 0.60


def price_in_range(client_price, candidate_price) -> bool:
    """Utility for reporting; not used to exclude candidates from semantic matching."""
    from decimal import Decimal

    client = Decimal(str(client_price))
    candidate = Decimal(str(candidate_price))
    if client == 0:
        return True
    ratio = float(candidate) / float(client)
    return (1 - PRICE_TOLERANCE) <= ratio <= (1 + PRICE_TOLERANCE)


def _evaluation_for_candidate(
    candidate: dict,
    *,
    sku_gate: bool,
    semantic_score: float | None,
    semantic_threshold: float,
    matched: bool,
    gate: str | None,
) -> dict:
    evaluation = {
        'title': candidate.get('title'),
        'price': candidate.get('price'),
        'url': candidate.get('url'),
        'sku_gate': sku_gate,
        'semantic_score': semantic_score,
        'semantic_threshold': semantic_threshold,
        'matched': matched,
        'gate': gate,
    }
    if matched:
        evaluation['reject_reason'] = None
    elif sku_gate:
        evaluation['reject_reason'] = None
    elif semantic_score is None:
        evaluation['reject_reason'] = 'semantic_not_evaluated'
    elif semantic_score < semantic_threshold:
        evaluation['reject_reason'] = (
            f'semantic_score {semantic_score} below threshold {semantic_threshold}'
        )
    else:
        evaluation['reject_reason'] = 'not_matched'
    return evaluation


def run_with_evaluations(
    client_product: ClientProduct,
    candidates: list[dict],
    semantic_threshold: int = 82,
) -> tuple[list[dict], list[dict]]:
    """
    Two-pass matcher returning confirmed matches and per-candidate evaluation details.

    Each evaluation includes sku_gate, semantic_score, semantic_threshold, matched,
    gate, and reject_reason for pilot/debug logging.
    """
    confirmed = []
    evaluations: list[dict] = []
    cosine_threshold = gate_semantic.threshold_from_site_setting(semantic_threshold)
    client_embedding = gate_semantic.embed_product(client_product)

    for candidate in candidates:
        identifiers = all_identifiers(candidate)

        if gate_sku.match(
            client_product.model,
            client_product.upc,
            identifiers,
            short_description=client_product.short_description,
        ):
            evaluations.append(
                _evaluation_for_candidate(
                    candidate,
                    sku_gate=True,
                    semantic_score=None,
                    semantic_threshold=cosine_threshold,
                    matched=True,
                    gate='sku',
                )
            )
            confirmed.append({**candidate, 'gate': 'sku', 'confidence': 1.0})
            continue

        semantic_score = gate_semantic.score_candidate(client_embedding, candidate)
        matched = semantic_score >= cosine_threshold
        evaluations.append(
            _evaluation_for_candidate(
                candidate,
                sku_gate=False,
                semantic_score=semantic_score,
                semantic_threshold=cosine_threshold,
                matched=matched,
                gate='semantic' if matched else None,
            )
        )
        if matched:
            confirmed.append({**candidate, 'gate': 'semantic', 'confidence': semantic_score})

    return confirmed, evaluations


def run(
    client_product: ClientProduct,
    candidates: list[dict],
    semantic_threshold: int = 82,
) -> list[dict]:
    """Return confirmed matches only."""
    matches, _ = run_with_evaluations(client_product, candidates, semantic_threshold)
    return matches
