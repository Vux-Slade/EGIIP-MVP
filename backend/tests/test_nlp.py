"""Tests for NLP processor."""
from app.services.nlp.processor import (
    content_hash,
    extractive_summary,
    extract_keywords,
    extract_entities,
    process_article_text,
)


def test_content_hash_stable():
    h1 = content_hash("Hello World")
    h2 = content_hash("  hello   world  ")
    assert h1 == h2
    assert len(h1) == 64


def test_summary_extractive():
    text = (
        "Eswatini is a landlocked country in Southern Africa. "
        "Mbabane is the capital city. "
        "The economy includes sugar and textiles. "
        "Tourism is growing in the Ezulwini valley."
    )
    s = extractive_summary(text, max_sentences=2)
    assert len(s) > 10
    assert "Eswatini" in s or "Mbabane" in s or "economy" in s.lower()


def test_keywords():
    kws = extract_keywords("Eswatini trade investment economy business market export sugar textiles")
    assert len(kws) >= 3


def test_entities_heuristic():
    ents = extract_entities("King Mswati III visited Mbabane and the University of Eswatini.")
    names = [e["name"].lower() for e in ents]
    assert any("mswati" in n or "mbabane" in n or "eswatini" in n for n in names)


def test_process_pipeline():
    result = process_article_text(
        title="Eswatini health programme update",
        description="Ministry reports progress.",
        content="Coverage expanded in Manzini region.",
    )
    assert "summary" in result
    assert "keywords" in result
    assert "content_hash" in result
