import numpy as np



from catalog.models import ClientProduct

from matching import embedding

from matching.utils.candidate import all_identifiers

from matching.utils.preprocessor import candidate_embedding_text, embedding_text



COSINE_THRESHOLD = 0.82





def embed_product(client_product: ClientProduct) -> list[float]:

    """Encode client product text on the fly (used when pgvector embedding is missing)."""

    text = embedding_text(

        client_product.manufacturer,

        client_product.model,

        client_product.short_description,

        collection=client_product.collection,

        color=client_product.color,

    )

    return embedding.embed_document(text)





def _embedding_as_list(embedding_vector) -> list[float]:

    if isinstance(embedding_vector, list):

        return embedding_vector

    if hasattr(embedding_vector, 'tolist'):

        return embedding_vector.tolist()

    return list(embedding_vector)





def client_embedding(client_product: ClientProduct) -> list[float]:

    """Return pre-stored pgvector embedding, or encode on the fly if missing."""

    if client_product.embedding is not None:

        return _embedding_as_list(client_product.embedding)

    return embed_product(client_product)





def cosine_similarity(left: list[float], right: list[float]) -> float:

    left_vec = np.asarray(left, dtype=float)

    right_vec = np.asarray(right, dtype=float)

    denominator = np.linalg.norm(left_vec) * np.linalg.norm(right_vec)

    if denominator == 0:

        return 0.0

    return float(np.dot(left_vec, right_vec) / denominator)





def threshold_from_site_setting(site_threshold: int | None = None) -> float:

    """Map CompetitorSite.fuzzy_threshold (0-100) to cosine similarity cutoff."""

    if site_threshold is None:

        return COSINE_THRESHOLD

    return round(site_threshold / 100, 3)





def score_candidate(

    client_embedding: list[float],

    candidate: dict,

) -> float:

    """Return cosine similarity for a candidate without applying the threshold."""

    candidate_text = candidate_embedding_text(

        candidate.get('title', ''),

        all_identifiers(candidate),

        manufacturer=candidate.get('manufacturer') or '',

        color=candidate.get('color') or '',

        collection=candidate.get('collection') or '',

        url=candidate.get('url') or '',

    )

    candidate_vector = embedding.embed_query(candidate_text)

    return round(cosine_similarity(client_embedding, candidate_vector), 4)





def match_candidate(

    client_embedding: list[float],

    candidate: dict,

    *,

    threshold: float = COSINE_THRESHOLD,

) -> tuple[bool, float]:

    """Compare a precomputed client embedding to a scraped candidate."""

    similarity = score_candidate(client_embedding, candidate)

    return similarity >= threshold, similarity





def match(

    client_product: ClientProduct,

    candidate: dict,

    *,

    threshold: float = COSINE_THRESHOLD,

) -> tuple[bool, float]:

    """Dense retrieval against a single candidate using stored or on-the-fly client embedding."""

    return match_candidate(

        client_embedding(client_product),

        candidate,

        threshold=threshold,

    )


