from rapidfuzz import fuzz

from matching.utils.preprocessor import clean_title

DEFAULT_THRESHOLD = 82


def match(
    client_title: str,
    candidate_title: str,
    threshold: int = DEFAULT_THRESHOLD,
) -> tuple[bool, float]:
    """
    Returns (matched, confidence).
    Uses token_set_ratio to handle word-order differences.
    """
    score = fuzz.token_set_ratio(clean_title(client_title), clean_title(candidate_title))
    return score >= threshold, round(score / 100, 3)
