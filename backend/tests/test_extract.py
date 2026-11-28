from app.services.collection import extract


def test_extract_existing_html_uses_regex_fallback_and_image_metadata(monkeypatch):
    monkeypatch.setattr(extract, "is_url_ssrf_safe", lambda *_args, **_kwargs: (True, "ok"))
    monkeypatch.setattr(extract, "can_fetch", lambda *_args, **_kwargs: (True, "allowed"))
    monkeypatch.setattr(extract, "TRAFILATURA_AVAILABLE", False)

    result = extract.extract_article_content(
        "https://publisher.example/story",
        existing_html=(
            '<meta property="og:image" content="/images/story.jpg">'
            "<article><p>Real publisher reporting about Eswatini.</p></article>"
        ),
    )

    assert result["error"] is None
    assert result["method"] == "regex_fallback"
    assert "Real publisher reporting about Eswatini." in result["excerpt"]
    assert result["image_url"] == "https://publisher.example/images/story.jpg"
