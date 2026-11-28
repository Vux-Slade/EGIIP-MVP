"""Tests for Eswatini relevance engine."""
from app.services.relevance.engine import compute_relevance, suggest_categories
from app.models.article import RelevanceLevel


def test_direct_relevance_title():
    r = compute_relevance(
        title="Eswatini and South Africa expand border cooperation",
        description="Officials met in Mbabane.",
    )
    assert r.score >= 0.5
    assert r.level in (RelevanceLevel.DIRECT, RelevanceLevel.INDIRECT)
    assert any("eswatini" in t or "mbabane" in t for t in r.matched_terms) or r.reasons


def test_maritime_flag_signal():
    r = compute_relevance(
        title="Bulk carrier listed under Eswatini flag in AIS data",
        content="The vessel claimed registration under the Eswatini flag while in international waters.",
    )
    assert r.score >= 0.4
    assert r.level != RelevanceLevel.NONE


def test_incidental_or_none():
    r = compute_relevance(
        title="Global sugar prices rise on weather concerns",
        description="Markets reacted to forecasts in Brazil and India.",
        content="No detailed reference to smaller African producers in this piece.",
    )
    assert r.level in (RelevanceLevel.NONE, RelevanceLevel.INCIDENTAL)


def test_categories_suggested():
    cats = suggest_categories("election parliament government minister policy in mbabane")
    assert "Politics and Governance" in cats or len(cats) >= 1


def test_youth_opportunities_receive_a_dedicated_category():
    cats = suggest_categories("Eswatini youth internship and scholarship opportunities")
    assert "Youth and Opportunities" in cats


def test_categories_do_not_match_words_embedded_inside_other_words():
    cats = suggest_categories("Sports department supports football training")
    assert "Sports" in cats
    assert "Maritime" not in cats
    assert "Culture" not in cats
