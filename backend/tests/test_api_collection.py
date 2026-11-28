from types import SimpleNamespace

from app.models.source import Source, SourceStatus, SourceType


def test_collect_endpoint_returns_task_status(client, db, auth_headers, monkeypatch):
    source = Source(
        name="Live test feed",
        url="https://example.com/feed.xml",
        source_type=SourceType.RSS,
        status=SourceStatus.ACTIVE,
        is_sample=False,
    )
    db.add(source)
    db.commit()

    monkeypatch.setattr(
        "app.api.routes.admin.collect_source.delay",
        lambda source_id: SimpleNamespace(id="task-123"),
    )

    response = client.post(
        f"/api/v1/admin/sources/{source.id}/collect",
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "status": "queued",
        "source_id": source.id,
        "task_id": "task-123",
    }


def test_collect_endpoint_reports_queue_failure(client, db, auth_headers, monkeypatch):
    source = Source(
        name="Unavailable queue test",
        url="https://example.com/feed.xml",
        source_type=SourceType.RSS,
        status=SourceStatus.ACTIVE,
        is_sample=False,
    )
    db.add(source)
    db.commit()

    def unavailable_queue(_source_id):
        raise RuntimeError("broker unavailable")

    monkeypatch.setattr("app.api.routes.admin.collect_source.delay", unavailable_queue)

    response = client.post(
        f"/api/v1/admin/sources/{source.id}/collect",
        headers=auth_headers,
    )

    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/json")
    assert "queue is unavailable" in response.json()["detail"]


def test_collect_endpoint_rejects_paused_source(client, db, auth_headers):
    source = Source(
        name="Paused sample feed",
        url="https://example.com/sample-feed.xml",
        source_type=SourceType.RSS,
        status=SourceStatus.PAUSED,
        is_sample=True,
    )
    db.add(source)
    db.commit()

    response = client.post(
        f"/api/v1/admin/sources/{source.id}/collect",
        headers=auth_headers,
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Source is not active"


def test_collect_endpoint_rejects_manual_reference(client, db, auth_headers):
    source = Source(
        name="Social reference",
        url="https://www.facebook.com/example/",
        source_type=SourceType.MANUAL,
        status=SourceStatus.ACTIVE,
        is_sample=False,
    )
    db.add(source)
    db.commit()

    response = client.post(
        f"/api/v1/admin/sources/{source.id}/collect",
        headers=auth_headers,
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Only RSS sources can be collected"


def test_new_manual_source_is_paused(client, auth_headers, monkeypatch):
    monkeypatch.setattr("app.api.routes.admin.is_url_safe", lambda _url: True)

    response = client.post(
        "/api/v1/admin/sources",
        headers=auth_headers,
        json={
            "name": "Eswatini Positive News — Facebook",
            "url": "https://www.facebook.com/eswatinipositivenews/",
            "source_type": "manual",
            "description": "Manual reference only",
        },
    )

    assert response.status_code == 201
    assert response.json()["source_type"] == "manual"
    assert response.json()["status"] == "paused"


def test_admin_can_mark_publisher_verified(client, db, auth_headers):
    source = Source(
        name="Public source",
        url="https://publisher.example/feed.xml",
        source_type=SourceType.RSS,
        status=SourceStatus.ACTIVE,
        is_verified=False,
    )
    db.add(source)
    db.commit()

    response = client.patch(
        f"/api/v1/admin/sources/{source.id}",
        headers=auth_headers,
        json={"is_verified": True},
    )

    assert response.status_code == 200
    assert response.json()["is_verified"] is True
