"""
scikit-learn TF-IDF keyword extraction, cosine near-duplicate detection,
and related-story grouping.
"""
import logging
from typing import List, Optional, Tuple, Dict, Any

logger = logging.getLogger("egiip.similarity")

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    import numpy as np
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False
    logger.warning("scikit-learn not available; falling back to simple methods")


def tfidf_keywords(texts: List[str], top_n: int = 12, max_features: int = 5000) -> List[List[str]]:
    """
    Extract top TF-IDF terms per document.
    Returns list of keyword lists aligned with input texts.
    """
    if not texts:
        return []
    if not SKLEARN_AVAILABLE:
        from app.services.nlp.processor import extract_keywords
        return [extract_keywords(t, top_n=top_n) for t in texts]

    cleaned = [t if t and t.strip() else " " for t in texts]
    try:
        vec = TfidfVectorizer(
            max_features=max_features,
            stop_words="english",
            ngram_range=(1, 2),
            min_df=1,
            max_df=0.95,
        )
        matrix = vec.fit_transform(cleaned)
        terms = vec.get_feature_names_out()
        results = []
        for i in range(matrix.shape[0]):
            row = matrix.getrow(i).toarray().ravel()
            if row.sum() == 0:
                results.append([])
                continue
            top_idx = row.argsort()[::-1][:top_n]
            kws = [terms[j] for j in top_idx if row[j] > 0]
            results.append(kws)
        return results
    except Exception as e:
        logger.warning("TF-IDF failed: %s", e)
        from app.services.nlp.processor import extract_keywords
        return [extract_keywords(t, top_n=top_n) for t in texts]


def cosine_near_duplicates(
    texts: List[str],
    threshold: float = 0.85,
) -> List[Optional[int]]:
    """
    For each document index, return the index of a near-duplicate earlier in the list,
    or None if unique. Uses cosine similarity on TF-IDF.
    """
    n = len(texts)
    if n == 0:
        return []
    if not SKLEARN_AVAILABLE or n == 1:
        return [None] * n

    cleaned = [t if t and t.strip() else " " for t in texts]
    try:
        vec = TfidfVectorizer(max_features=3000, stop_words="english", ngram_range=(1, 2))
        matrix = vec.fit_transform(cleaned)
        sim = cosine_similarity(matrix)
        result: List[Optional[int]] = [None] * n
        for i in range(n):
            for j in range(i):
                if sim[i, j] >= threshold:
                    result[i] = j
                    break
        return result
    except Exception as e:
        logger.warning("cosine_near_duplicates failed: %s", e)
        return [None] * n


def find_related_stories(
    query_text: str,
    candidate_texts: List[str],
    candidate_ids: List[int],
    threshold: float = 0.35,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """
    Rank candidate articles by cosine similarity to query_text.
    Returns list of {id, score}.
    """
    if not candidate_texts or not SKLEARN_AVAILABLE:
        return []
    try:
        corpus = [query_text or " "] + [t or " " for t in candidate_texts]
        vec = TfidfVectorizer(max_features=3000, stop_words="english", ngram_range=(1, 2))
        matrix = vec.fit_transform(corpus)
        sims = cosine_similarity(matrix[0:1], matrix[1:]).ravel()
        ranked = sorted(
            [{"id": candidate_ids[i], "score": float(sims[i])} for i in range(len(sims))],
            key=lambda x: -x["score"],
        )
        return [r for r in ranked if r["score"] >= threshold][:top_k]
    except Exception as e:
        logger.warning("find_related_stories failed: %s", e)
        return []


def pairwise_similarity(text_a: str, text_b: str) -> float:
    """Single pair cosine similarity."""
    if not SKLEARN_AVAILABLE:
        # Jaccard on words as fallback
        wa = set((text_a or "").lower().split())
        wb = set((text_b or "").lower().split())
        if not wa or not wb:
            return 0.0
        return len(wa & wb) / len(wa | wb)
    try:
        vec = TfidfVectorizer(stop_words="english")
        m = vec.fit_transform([text_a or " ", text_b or " "])
        return float(cosine_similarity(m[0:1], m[1:2])[0, 0])
    except Exception:
        return 0.0
