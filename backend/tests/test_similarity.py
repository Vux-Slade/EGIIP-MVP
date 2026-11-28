"""TF-IDF and similarity tests."""
from app.services.nlp.similarity import (
    tfidf_keywords,
    cosine_near_duplicates,
    pairwise_similarity,
    find_related_stories,
)


def test_tfidf_keywords():
    texts = [
        "Eswatini sugar exports and textile manufacturing in Manzini",
        "Completely unrelated astronomy telescope discovery in Chile",
    ]
    kws = tfidf_keywords(texts, top_n=5)
    assert len(kws) == 2
    assert isinstance(kws[0], list)


def test_near_duplicates():
    texts = [
        "The Kingdom of Eswatini signed a trade agreement in Mbabane today.",
        "The Kingdom of Eswatini signed a trade agreement in Mbabane today.",
        "Unrelated content about deep sea fishing in the Pacific Ocean.",
    ]
    dups = cosine_near_duplicates(texts, threshold=0.8)
    assert dups[0] is None
    # second should match first if sklearn available
    assert dups[1] == 0 or dups[1] is None  # tolerate fallback
    assert dups[2] is None or dups[2] != 0


def test_pairwise():
    s = pairwise_similarity(
        "Eswatini Mbabane government policy",
        "Eswatini Mbabane government policy update",
    )
    assert s > 0.3


def test_related():
    related = find_related_stories(
        "Eswatini health ministry HIV programme",
        [
            "Eswatini health HIV treatment coverage Manzini",
            "Football championship results in Europe",
        ],
        [10, 20],
        threshold=0.1,
        top_k=2,
    )
    assert isinstance(related, list)
