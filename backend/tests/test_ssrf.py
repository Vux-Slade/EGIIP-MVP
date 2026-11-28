"""SSRF protection tests."""
import gzip

import httpx

from app.core.config import settings
from app.services.collection import ssrf
from app.services.collection.ssrf import is_url_ssrf_safe, _is_blocked_ip


def test_block_loopback():
    ok, reason = is_url_ssrf_safe("http://127.0.0.1/secret", resolve_dns=False)
    assert not ok


def test_block_localhost_name():
    ok, _ = is_url_ssrf_safe("http://localhost/admin", resolve_dns=False)
    assert not ok


def test_block_private_ip():
    ok, _ = is_url_ssrf_safe("http://192.168.1.10/x", resolve_dns=False)
    assert not ok
    ok, _ = is_url_ssrf_safe("http://10.0.0.5/x", resolve_dns=False)
    assert not ok


def test_block_link_local():
    assert _is_blocked_ip("169.254.169.254")  # cloud metadata


def test_allow_public_https():
    ok, reason = is_url_ssrf_safe("https://example.com/feed.xml", resolve_dns=False)
    assert ok, reason


def test_block_non_http():
    ok, _ = is_url_ssrf_safe("file:///etc/passwd", resolve_dns=False)
    assert not ok
    ok, _ = is_url_ssrf_safe("ftp://example.com/a", resolve_dns=False)
    assert not ok


def test_safe_get_returns_decoded_compressed_body(monkeypatch):
    content = b"User-agent: *\nAllow: /\n"
    compressed = gzip.compress(content)
    real_client = httpx.Client
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            headers={
                "Content-Encoding": "gzip",
                "Content-Length": str(len(compressed)),
            },
            content=compressed,
        )
    )

    monkeypatch.setattr(ssrf, "is_url_ssrf_safe", lambda *_args, **_kwargs: (True, "ok"))
    monkeypatch.setattr(settings, "COLLECTION_RATE_LIMIT_SECONDS", 0)
    monkeypatch.setattr(
        ssrf.httpx,
        "Client",
        lambda **_kwargs: real_client(transport=transport, follow_redirects=False),
    )

    response, error = ssrf.safe_http_get("https://example.com/robots.txt")

    assert error is None
    assert response.text == content.decode()
    assert "content-encoding" not in response.headers
