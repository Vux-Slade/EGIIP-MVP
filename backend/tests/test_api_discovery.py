"""Public discovery and review workflow tests."""
from datetime import datetime, timezone

from app.models.article import Article, ArticleStatus, RelevanceLevel
from app.models.entity import ArticleEntity, Entity, EntityType
from app.models.source import Source, SourceStatus, SourceType


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_list_approved_only(client, sample_approved_article, sample_pending_article):
    r = client.get("/api/v1/articles")
    assert r.status_code == 200
    data = r.json()
    assert data["total"] >= 1
    for item in data["items"]:
        assert item["status"] == "approved"


def test_get_approved_article(client, sample_approved_article):
    r = client.get(f"/api/v1/articles/{sample_approved_article.id}")
    assert r.status_code == 200
    assert "Eswatini" in r.json()["title"]


def test_article_shows_original_publisher_name(client, db, sample_approved_article):
    sample_approved_article.publisher_name = "Times of Eswatini"
    db.commit()

    response = client.get(f"/api/v1/articles/{sample_approved_article.id}")

    assert response.status_code == 200
    assert response.json()["source_name"] == "Times of Eswatini"


def test_article_falls_back_to_original_publisher_host(client, db):
    source = Source(
        name="Bing News — Eswatini",
        url="https://www.bing.com/news/search?q=Eswatini&format=rss",
        source_type=SourceType.RSS,
        status=SourceStatus.ACTIVE,
    )
    db.add(source)
    db.flush()
    article = Article(
        source_id=source.id,
        title="RSTP technology update",
        url="https://eswatinipositivenews.online/rstp-update/",
        status=ArticleStatus.APPROVED,
        is_sample=False,
    )
    db.add(article)
    db.commit()

    response = client.get(f"/api/v1/articles/{article.id}")

    assert response.status_code == 200
    assert response.json()["source_name"] == "Eswatini Positive News"


def test_pending_not_public(client, sample_pending_article):
    r = client.get(f"/api/v1/articles/{sample_pending_article.id}")
    assert r.status_code == 404


def test_search(client, sample_approved_article):
    r = client.get("/api/v1/articles", params={"q": "Eswatini"})
    assert r.status_code == 200
    assert r.json()["total"] >= 1


def test_trending_keeps_all_section_counts_for_the_sections_page(
    client, db, sample_approved_article
):
    sample_approved_article.categories = [
        "Politics and Governance",
        "Economy and Business",
        "International Relations",
        "Maritime",
        "Security",
        "Education",
        "Health",
        "Culture",
        "Sports",
    ]
    db.commit()

    response = client.get("/api/v1/articles/trending")

    assert response.status_code == 200
    result = response.json()
    assert len(result["categories"]) == 8
    assert "Sports" not in {category["name"] for category in result["categories"]}
    assert "Sports" in {category["name"] for category in result["category_counts"]}


def test_search_discovers_and_queues_live_results_for_uncached_query(
    client, db, monkeypatch
):
    source = Source(
        name="Bing News — Eswatini",
        url="https://www.bing.com/news/search?q=Eswatini&format=rss",
        source_type=SourceType.RSS,
        status=SourceStatus.ACTIVE,
        is_sample=False,
    )
    db.add(source)
    db.commit()
    queued_ids = []
    feed_entry = {
        "title": "RSTP launches Eswatini innovation programme",
        "url": "https://times.co.sz/rstp-innovation",
        "external_id": "rstp-story-1",
        "publisher_name": "Times of Eswatini",
        "author": "Technology desk",
        "published_at": datetime.now(timezone.utc),
        "description": "The Royal Science and Technology Park announced a new innovation programme.",
        "content_excerpt": None,
    }
    monkeypatch.setattr(
        "app.api.routes.articles.fetch_feed",
        lambda url, timeout: {
            "error": None,
            "entries": [feed_entry],
            "requested_url": url,
            "timeout": timeout,
        },
    )
    monkeypatch.setattr(
        "app.api.routes.articles.process_article_task.delay",
        lambda article_id: queued_ids.append(article_id),
    )

    response = client.get("/api/v1/articles/discover", params={"q": "RSTP"})

    assert response.status_code == 200
    result = response.json()
    assert result["search_term"] == "RSTP Eswatini"
    assert result["searched_terms"] == ["RSTP Eswatini", "RSTP Swaziland"]
    assert result["total"] == 1
    assert result["items"][0]["source_name"] == "Times of Eswatini"
    assert result["items"][0]["url"] == feed_entry["url"]
    assert queued_ids == [result["items"][0]["id"]]
    article = db.query(Article).filter(Article.url == feed_entry["url"]).one()
    assert article.status == ArticleStatus.DISCOVERED
    assert article.is_sample is False


def test_live_discovery_uses_swaziland_alias_when_primary_search_is_empty(
    client, monkeypatch
):
    legacy_entry = {
        "title": "RSTP partnership reported in Swaziland",
        "url": "https://publisher.example/rstp-partnership",
        "external_id": "rstp-legacy-1",
        "publisher_name": "Publisher Example",
        "published_at": datetime.now(timezone.utc),
        "description": "A report about RSTP in Swaziland.",
        "content_excerpt": None,
    }

    def fake_fetch_feed(url, timeout):
        if "Swaziland" in url:
            return {"error": None, "entries": [legacy_entry]}
        return {"error": None, "entries": []}

    monkeypatch.setattr("app.api.routes.articles.fetch_feed", fake_fetch_feed)
    monkeypatch.setattr(
        "app.api.routes.articles.process_article_task.delay",
        lambda _article_id: None,
    )

    response = client.get("/api/v1/articles/discover", params={"q": "RSTP"})

    assert response.status_code == 200
    result = response.json()
    assert result["total"] == 1
    assert result["search_term"] == "RSTP Eswatini"
    assert result["searched_terms"] == ["RSTP Eswatini", "RSTP Swaziland"]
    assert result["items"][0]["url"] == legacy_entry["url"]


def test_live_discovery_does_not_resurface_archived_or_duplicate_stories(
    client, db, monkeypatch
):
    archived = Article(
        title="Previously filtered unrelated report",
        url="https://publisher.example/archived-report",
        status=ArticleStatus.ARCHIVED,
        is_sample=False,
    )
    duplicate = Article(
        title="Previously identified duplicate",
        url="https://publisher.example/duplicate-report",
        status=ArticleStatus.DISCOVERED,
        is_duplicate=True,
        is_sample=False,
    )
    db.add_all([archived, duplicate])
    db.commit()
    entries = [
        {
            "title": article.title,
            "url": article.url,
            "external_id": article.url,
            "description": "A report mentioning the requested topic.",
            "published_at": datetime.now(timezone.utc),
        }
        for article in (archived, duplicate)
    ]
    monkeypatch.setattr(
        "app.api.routes.articles.fetch_feed",
        lambda _url, timeout: {"error": None, "entries": entries},
    )
    queued_ids = []
    monkeypatch.setattr(
        "app.api.routes.articles.process_article_task.delay",
        lambda article_id: queued_ids.append(article_id),
    )

    response = client.get("/api/v1/articles/discover", params={"q": "RSTP"})

    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert queued_ids == []


def test_live_discovery_uses_selected_section_without_search_words(client, monkeypatch):
    captured_urls = []
    monkeypatch.setattr(
        "app.api.routes.articles.fetch_feed",
        lambda url, timeout: (
            captured_urls.append(url)
            or {"error": None, "entries": []}
        ),
    )

    response = client.get(
        "/api/v1/articles/discover",
        params={"category": "Sports"},
    )

    assert response.status_code == 200
    assert response.json()["search_term"] == "sports football athletics Eswatini"
    assert response.json()["searched_terms"] == [
        "sports football athletics Eswatini",
        "sports football athletics Swaziland",
    ]
    assert any("sports+football+athletics+Eswatini" in url for url in captured_urls)
    assert any("sports+football+athletics+Swaziland" in url for url in captured_urls)


def test_live_discovery_without_filters_defaults_to_eswatini_news(client, monkeypatch):
    captured_urls = []
    monkeypatch.setattr(
        "app.api.routes.articles.fetch_feed",
        lambda url, timeout: (
            captured_urls.append(url)
            or {"error": None, "entries": []}
        ),
    )

    response = client.get("/api/v1/articles/discover")

    assert response.status_code == 200
    assert response.json()["search_term"] == "news Eswatini"
    assert "news+Eswatini" in captured_urls[0]
    assert "news+Swaziland" in captured_urls[1]


def test_searching_relevance_label_falls_back_to_general_live_news(client, monkeypatch):
    captured_urls = []
    monkeypatch.setattr(
        "app.api.routes.articles.fetch_feed",
        lambda url, timeout: (
            captured_urls.append(url)
            or {"error": None, "entries": []}
        ),
    )

    response = client.get(
        "/api/v1/articles/discover",
        params={"q": "incidental"},
    )

    assert response.status_code == 200
    assert response.json()["interpreted_as_relevance"] == "incidental"
    assert response.json()["search_term"] == "news Eswatini"
    assert "news+Eswatini" in captured_urls[0]


def test_opportunity_discovery_applies_topic_location_and_deadline_filters(
    client, db, monkeypatch
):
    source = Source(
        name="Bing News — Eswatini",
        url="https://www.bing.com/news/search?q=Eswatini&format=rss",
        source_type=SourceType.RSS,
        status=SourceStatus.ACTIVE,
        is_sample=False,
    )
    trusted_publisher = Source(
        name="Times of Eswatini",
        url="https://times.co.sz/feed/",
        source_type=SourceType.RSS,
        status=SourceStatus.ACTIVE,
        is_verified=True,
    )
    db.add_all([source, trusted_publisher])
    db.commit()
    captured_urls = []
    entries = [
        {
            "title": "Mbabane scholarship opportunity",
            "url": "https://times.co.sz/mbabane-scholarship",
            "external_id": "scholarship-1",
            "publisher_name": "Bing News",
            "published_at": datetime.now(timezone.utc),
            "description": "Applications close 30 June 2027 for youth in Mbabane.",
            "content_excerpt": None,
        },
        {
            "title": "Scholarship closing date already passed",
            "url": "https://example.org/old-scholarship",
            "external_id": "scholarship-2",
            "publisher_name": None,
            "published_at": datetime.now(timezone.utc),
            "description": "Closing date: 1 May 2026.",
            "content_excerpt": None,
        },
    ]

    def fake_fetch_feed(url, timeout):
        captured_urls.append(url)
        return {"error": None, "entries": entries}

    monkeypatch.setattr("app.api.routes.articles.fetch_feed", fake_fetch_feed)
    monkeypatch.setattr(
        "app.api.routes.articles.process_article_task.delay",
        lambda _article_id: None,
    )

    response = client.get(
        "/api/v1/articles/discover",
        params={
            "kind": "scholarships",
            "location": "Mbabane",
            "closing_before": "2027-12-31",
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert result["search_term"] == "scholarships bursaries Mbabane Eswatini"
    assert any("scholarships+bursaries+Mbabane+Eswatini" in url for url in captured_urls)
    assert any("scholarships+bursaries+Mbabane+Swaziland" in url for url in captured_urls)
    assert len(result["items"]) == 1
    item = result["items"][0]
    assert item["source_name"] == "Times of Eswatini"
    assert item["discovered_via"] == "Bing News"
    assert "publisher_verified" not in item
    assert "publisher_source_reviewed" not in item
    assert item["deadline"] == "2027-06-30"


def test_live_search_reports_feed_errors(client, monkeypatch):
    monkeypatch.setattr(
        "app.api.routes.articles.fetch_feed",
        lambda *_args, **_kwargs: {"error": "robots blocked", "entries": []},
    )

    response = client.get("/api/v1/articles/discover", params={"q": "RSTP"})

    assert response.status_code == 502
    assert response.json()["detail"] == "Live news search is temporarily unavailable"


def test_stats(client, sample_approved_article):
    r = client.get("/api/v1/articles/stats")
    assert r.status_code == 200
    body = r.json()
    assert body["approved_articles"] >= 1


def test_auto_published_live_article_is_public_and_counted(client, db, auth_headers):
    source = Source(
        name="Live test publisher",
        url="https://publisher.example/feed.xml",
        source_type=SourceType.RSS,
        status=SourceStatus.ACTIVE,
        is_sample=False,
    )
    db.add(source)
    db.flush()
    article = Article(
        source_id=source.id,
        title="Eswatini policy update from a live source",
        url="https://publisher.example/eswatini-policy",
        summary="A published story brief.",
        status=ArticleStatus.APPROVED,
        relevance_score=0.9,
        relevance_level=RelevanceLevel.DIRECT,
        is_sample=False,
        auto_published_at=datetime.now(timezone.utc),
    )
    db.add(article)
    db.commit()
    article_id = article.id

    public_response = client.get("/api/v1/articles")
    assert public_response.status_code == 200
    assert article_id in {item["id"] for item in public_response.json()["items"]}
    latest_response = client.get("/api/v1/articles/latest?limit=10")
    assert latest_response.status_code == 200
    assert article_id in {item["id"] for item in latest_response.json()}

    stats_response = client.get("/api/v1/admin/stats", headers=auth_headers)
    assert stats_response.status_code == 200
    assert stats_response.json()["auto_published_articles"] == 1


def test_admin_can_feature_and_unpublish_published_article(client, auth_headers, sample_approved_article):
    article_id = sample_approved_article.id
    feature_response = client.post(
        f"/api/v1/admin/articles/{article_id}/feature",
        headers=auth_headers,
    )
    assert feature_response.status_code == 200
    assert feature_response.json()["is_featured"] is True

    unpublish_response = client.post(
        f"/api/v1/admin/articles/{article_id}/unpublish",
        headers=auth_headers,
    )
    assert unpublish_response.status_code == 200
    assert client.get(f"/api/v1/articles/{article_id}").status_code == 404


def test_analyst_correction_updates_public_brief_and_is_recorded(client, auth_headers, sample_approved_article):
    response = client.post(
        "/api/v1/corrections",
        headers=auth_headers,
        json={
            "article_id": sample_approved_article.id,
            "field_name": "summary",
            "old_value": sample_approved_article.summary,
            "new_value": "Corrected brief with clarified context.",
            "reason": "Editorial correction",
        },
    )
    assert response.status_code == 201
    public_response = client.get(f"/api/v1/articles/{sample_approved_article.id}")
    assert public_response.status_code == 200
    assert public_response.json()["summary"] == "Corrected brief with clarified context."

    corrections = client.get(
        "/api/v1/corrections",
        headers=auth_headers,
        params={"article_id": sample_approved_article.id},
    )
    assert corrections.status_code == 200
    assert corrections.json()["items"][0]["reason"] == "Editorial correction"
    assert corrections.json()["items"][0]["old_value"] == sample_approved_article.summary


def test_review_and_approve(client, auth_headers, sample_pending_article):
    # Queue
    r = client.get("/api/v1/admin/review/queue", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["total"] >= 1

    # Approve
    r = client.post(
        f"/api/v1/admin/review/articles/{sample_pending_article.id}",
        headers=auth_headers,
        json={"decision": "approved", "notes": "Looks good", "relevance_confirmed": True},
    )
    assert r.status_code == 200
    assert r.json()["new_status"] == "approved"

    # Now public
    r = client.get(f"/api/v1/articles/{sample_pending_article.id}")
    assert r.status_code == 200


def test_entities_list(client, sample_approved_article):
    r = client.get("/api/v1/entities")
    assert r.status_code == 200
    assert "items" in r.json()


def test_public_entity_browser_exposes_only_approved_story_entities(
    client, db, sample_approved_article, sample_pending_article
):
    public_entity = Entity(
        name="Public Mbabane",
        normalized_name="public mbabane",
        entity_type=EntityType.LOCATION,
        mention_count=1,
    )
    pending_entity = Entity(
        name="Pending-only institution",
        normalized_name="pending-only institution",
        entity_type=EntityType.ORGANIZATION,
        mention_count=1,
    )
    db.add_all([public_entity, pending_entity])
    db.flush()
    db.add_all([
        ArticleEntity(article_id=sample_approved_article.id, entity_id=public_entity.id, mention_count=2),
        ArticleEntity(article_id=sample_pending_article.id, entity_id=pending_entity.id, mention_count=1),
    ])
    db.commit()

    entities_response = client.get("/api/v1/entities")
    assert entities_response.status_code == 200
    entities = entities_response.json()["items"]
    assert public_entity.id in {entity["id"] for entity in entities}
    assert pending_entity.id not in {entity["id"] for entity in entities}
    assert next(entity for entity in entities if entity["id"] == public_entity.id)["mention_count"] == 2

    public_detail = client.get(f"/api/v1/entities/{public_entity.id}")
    assert public_detail.status_code == 200
    assert [item["id"] for item in public_detail.json()["articles"]] == [sample_approved_article.id]
    assert client.get(f"/api/v1/entities/{pending_entity.id}").status_code == 404


def test_public_entity_pages_serve_list_and_detail_template(client):
    assert client.get("/entities").status_code == 200
    assert client.get("/entities/12").status_code == 200


def test_public_about_and_entity_pages_use_current_briefing_ui(client):
    entities = client.get("/entities")
    about = client.get("/about")
    home = client.get("/")
    login = client.get("/login")

    assert entities.status_code == about.status_code == home.status_code == login.status_code == 200
    assert entities.headers["cache-control"].startswith("no-store")
    assert about.headers["cache-control"].startswith("no-store")
    assert "Who’s in the story?" in entities.text
    assert 'class="briefing-page"' in about.text
    assert "How the briefing works" in about.text
    for path in ("/", "/search", "/categories", "/entities", "/about", "/graph"):
        page = client.get(path)
        assert page.status_code == 200
        assert 'href="/admin"' not in page.text
        assert 'href="/login"' not in page.text
    assert "Sign in" in login.text
    assert 'value="admin@egiip.local"' not in login.text


def test_events_list(client):
    r = client.get("/api/v1/events")
    assert r.status_code == 200
    assert "items" in r.json()
