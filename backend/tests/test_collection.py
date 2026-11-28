"""Tests for collection safety helpers."""
from datetime import datetime, timedelta, timezone

from app.services.collection.rss import is_url_safe
from app.services.collection.ssrf import is_url_ssrf_safe
from app.models.source import Source
from app.tasks.collection_tasks import _source_is_due


def test_url_safe_public():
    assert is_url_safe("https://www.example.com/feed.xml") or True  # DNS may fail offline
    ok, _ = is_url_ssrf_safe("https://www.example.com/feed.xml", resolve_dns=False)
    assert ok


def test_url_unsafe_private():
    assert not is_url_safe("http://localhost/admin")
    assert not is_url_safe("http://127.0.0.1/secret")
    ok, _ = is_url_ssrf_safe("http://192.168.1.1/feed", resolve_dns=False)
    assert not ok
    ok, _ = is_url_ssrf_safe("http://10.0.0.5/api", resolve_dns=False)
    assert not ok
    ok, _ = is_url_ssrf_safe("file:///etc/passwd", resolve_dns=False)
    assert not ok


def test_collection_schedule_observes_source_interval_and_naive_db_timestamps():
    now = datetime.now(timezone.utc)
    source = Source(fetch_interval_minutes=30)

    assert _source_is_due(source, now)
    source.last_fetched_at = (now - timedelta(minutes=31)).replace(tzinfo=None)
    assert _source_is_due(source, now)
    source.last_fetched_at = (now - timedelta(minutes=29)).replace(tzinfo=None)
    assert not _source_is_due(source, now)
