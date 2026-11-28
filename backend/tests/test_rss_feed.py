from types import SimpleNamespace

import httpx

from app.services.collection import rss


def test_feed_uses_publisher_url_and_limits_html_excerpt(monkeypatch):
    publisher_url = "https://publisher.example.com/eswatini-story"
    entry = SimpleNamespace(
        title="Eswatini announces new policy",
        link="https://news.google.com/rss/articles/example",
        source={"href": publisher_url, "title": "Example Publisher"},
        summary="<p>Eswatini policy update</p>",
        author="Reporter",
        id="item-1",
        content=[{"value": "<p>Eswatini policy update</p><script>hidden</script>"}],
    )
    parsed = SimpleNamespace(
        bozo=False,
        feed=SimpleNamespace(title="Test feed", link=None, description=None),
        entries=[entry],
    )
    response = httpx.Response(200, content=b"<rss/>")

    monkeypatch.setattr(rss, "is_url_ssrf_safe", lambda *_args, **_kwargs: (True, "ok"))
    monkeypatch.setattr(rss, "can_fetch", lambda *_args, **_kwargs: (True, "allowed"))
    monkeypatch.setattr(rss, "safe_http_get", lambda *_args, **_kwargs: (response, None))
    monkeypatch.setattr(rss.feedparser, "parse", lambda _content: parsed)

    result = rss.fetch_feed("https://feeds.example.com/eswatini.xml")

    assert result["error"] is None
    assert result["entries"][0]["url"] == publisher_url
    assert result["entries"][0]["publisher_name"] == "Example Publisher"
    assert "hidden" not in result["entries"][0]["content_excerpt"]


def test_bing_feed_link_uses_original_publisher_url(monkeypatch):
    publisher_url = "https://publisher.example.com/eswatini-story"
    entry = SimpleNamespace(
        title="Eswatini announcement",
        link="https://www.bing.com/news/apiclick.aspx?url=https%3A%2F%2Fpublisher.example.com%2Feswatini-story",
        source=None,
        summary="Eswatini announcement",
        author=None,
        id="item-2",
    )
    parsed = SimpleNamespace(
        bozo=False,
        feed=SimpleNamespace(title="Test feed", link=None, description=None),
        entries=[entry],
    )
    response = httpx.Response(200, content=b"<rss/>")

    monkeypatch.setattr(rss, "is_url_ssrf_safe", lambda *_args, **_kwargs: (True, "ok"))
    monkeypatch.setattr(rss, "can_fetch", lambda *_args, **_kwargs: (True, "allowed"))
    monkeypatch.setattr(rss, "safe_http_get", lambda *_args, **_kwargs: (response, None))
    monkeypatch.setattr(rss.feedparser, "parse", lambda _content: parsed)

    result = rss.fetch_feed("https://feeds.example.com/eswatini.xml")

    assert result["entries"][0]["url"] == publisher_url


def test_publisher_labels_replace_aggregator_and_normalize_known_domains():
    assert rss.resolved_publisher_name(
        "Bing News", "https://times.co.sz/news/story"
    ) == "Times of Eswatini"
    assert rss.resolved_publisher_name(
        "times.co.sz", "https://times.co.sz/news/story"
    ) == "Times of Eswatini"
    assert rss.resolved_publisher_name(
        "Eswatini Observer", "https://www.eswatiniobserver.com/story"
    ) == "Eswatini Observer"
    assert rss.resolved_publisher_name(
        "Bing News", "https://independentnews.co.sz/story"
    ) == "Independent News Eswatini"
    assert rss.resolved_publisher_name(
        "Bing News", "https://eswatinifinancialtimes.africa/story"
    ) == "Eswatini Financial Times"
    assert rss.resolved_publisher_name(
        "Bing News", "https://swazilandnews.co.za/story"
    ) == "Swaziland News"
    assert rss.resolved_publisher_name(
        "Bing News", "https://eswaculturemagazine.blogspot.com/story"
    ) == "Culture Magazine Eswatini"
