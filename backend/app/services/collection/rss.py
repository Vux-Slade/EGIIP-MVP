"""
RSS / Atom feed collection using feedparser and httpx.
Uses SSRF protection, robots.txt, rate-friendly headers.
"""
import logging
import re
import html
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from urllib.parse import parse_qs, urlparse

import feedparser

from app.core.config import settings
from app.services.collection.ssrf import is_url_ssrf_safe, safe_http_get
from app.services.collection.robots import can_fetch

logger = logging.getLogger("egiip.collection")


def _plain_text(value: str) -> str:
    value = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", value or "")
    value = re.sub(r"(?s)<[^>]*>", " ", value)
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def _safe_parse_date(entry) -> Optional[datetime]:
    for key in ("published_parsed", "updated_parsed"):
        val = getattr(entry, key, None)
        if val:
            try:
                return datetime(*val[:6], tzinfo=timezone.utc)
            except Exception:
                pass
    return None


def publisher_name_from_url(url: str) -> Optional[str]:
    host = (urlparse(url).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if not host or host in {"bing.com", "news.google.com"}:
        return None
    known_publishers = {
        "times.co.sz": "Times of Eswatini",
        "eswatiniobserver.com": "Eswatini Observer",
        "observer.org.sz": "Eswatini Observer",
        "independentnews.co.sz": "Independent News Eswatini",
        "eswatinifinancialtimes.africa": "Eswatini Financial Times",
        "insidebiz.co.sz": "Inside Business",
        "swazilandnews.co.za": "Swaziland News",
        "newswaziland.org": "Swaziland News",
        "eswatinipositivenews.online": "Eswatini Positive News",
        "jtmmedianetwork.com": "JTM Media",
        "thenation.co.sz": "The Nation",
        "tertiaryhub.co.sz": "Tertiary Hub News",
        "eswaculturemagazine.blogspot.com": "Culture Magazine Eswatini",
        "dw.com": "Deutsche Welle",
        "bbc.com": "BBC News",
        "bbc.co.uk": "BBC News",
        "news24.com": "News24",
        "dailymaverick.co.za": "Daily Maverick",
        "iol.co.za": "IOL News",
        "sabcnews.com": "SABC News",
    }
    return known_publishers.get(host, host)


def is_aggregator_name(name: Optional[str]) -> bool:
    normalized = (name or "").casefold()
    return "bing news" in normalized or "google news" in normalized


def resolved_publisher_name(name: Optional[str], url: str) -> Optional[str]:
    url_name = publisher_name_from_url(url)
    if name and not is_aggregator_name(name):
        name_host = name.casefold().removeprefix("www.")
        url_host = (urlparse(url).hostname or "").casefold().removeprefix("www.")
        if url_name and name_host == url_host:
            return url_name
        return name
    return url_name or name


def is_url_safe(url: str) -> bool:
    """Backward-compatible wrapper."""
    ok, _ = is_url_ssrf_safe(url, resolve_dns=True)
    return ok


def fetch_feed(url: str, timeout: int = None) -> Dict[str, Any]:
    """
    Fetch and parse an RSS/Atom feed with SSRF + robots checks.
    """
    timeout = timeout or settings.COLLECTION_TIMEOUT_SECONDS
    result = {"entries": [], "feed_info": {}, "error": None, "status_code": None}

    ok, reason = is_url_ssrf_safe(url, resolve_dns=True)
    if not ok:
        result["error"] = f"SSRF blocked: {reason}"
        return result

    resp, err = safe_http_get(
        url,
        timeout=float(timeout),
        max_bytes=2_000_000,
        user_agent=settings.COLLECTION_USER_AGENT,
        headers={"Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"},
        respect_robots=False,
    )
    if err or resp is None:
        result["error"] = err or "fetch failed"
        return result

    result["status_code"] = resp.status_code
    if resp.status_code >= 400:
        result["error"] = f"HTTP {resp.status_code}"
        return result

    content = resp.text if hasattr(resp, "text") else resp.content.decode("utf-8", errors="replace")

    try:
        parsed = feedparser.parse(content)
        if parsed.bozo and not parsed.entries:
            result["error"] = f"Feed parse error: {getattr(parsed, 'bozo_exception', 'unknown')}"
            return result

        result["feed_info"] = {
            "title": getattr(parsed.feed, "title", None),
            "link": getattr(parsed.feed, "link", None),
            "description": getattr(parsed.feed, "description", None),
        }

        entries = []
        for entry in parsed.entries[:50]:
            title = getattr(entry, "title", "") or "Untitled"
            link = getattr(entry, "link", "") or ""
            if not link:
                continue
            source = getattr(entry, "source", None)
            publisher_url = source.get("href") if source else None
            publisher_name = source.get("title") if source else None
            parsed_link = urlparse(link)
            if not publisher_url and parsed_link.hostname == "www.bing.com" and parsed_link.path == "/news/apiclick.aspx":
                publisher_url = (parse_qs(parsed_link.query).get("url") or [None])[0]
            if publisher_url:
                publisher_ok, _ = is_url_ssrf_safe(publisher_url, resolve_dns=True)
                if not publisher_ok:
                    logger.warning("Skipping unsafe publisher URL in feed entry: %s", publisher_url[:300])
                    continue
                link = publisher_url
            publisher_name = resolved_publisher_name(publisher_name, link)
            link_ok, _ = is_url_ssrf_safe(link, resolve_dns=True)
            if not link_ok:
                logger.warning("Skipping unsafe feed entry URL: %s", link[:300])
                continue
            page_allowed, _ = can_fetch(link, user_agent="EGIIP-Bot")
            summary = getattr(entry, "summary", None) or getattr(entry, "description", None)
            author = getattr(entry, "author", None)
            published = _safe_parse_date(entry)
            guid = getattr(entry, "id", None) or getattr(entry, "guid", None) or link
            content_text = None
            if hasattr(entry, "content") and entry.content:
                content_text = entry.content[0].get("value") if isinstance(entry.content, list) else str(entry.content)
            if not content_text:
                content_text = summary

            image_candidates = []
            for media_field in ("media_thumbnail", "media_content", "enclosures"):
                raw_items = getattr(entry, media_field, []) or []
                media_items = [raw_items] if isinstance(raw_items, dict) else list(raw_items)
                for media_item in media_items:
                    if isinstance(media_item, dict):
                        media_url = media_item.get("url") or media_item.get("href")
                        media_type = (media_item.get("type") or "").lower()
                        if media_url and (media_type.startswith("image/") or media_field != "enclosures"):
                            image_candidates.append(media_url)

            # Check direct entry.image or entry.enclosure
            entry_img = getattr(entry, "image", None)
            if isinstance(entry_img, dict) and entry_img.get("href"):
                image_candidates.append(entry_img["href"])

            # Extract <img> tags from RSS summary/content if no media tag exists
            html_blobs = [summary or ""]
            if hasattr(entry, "content") and entry.content:
                for c in entry.content:
                    if isinstance(c, dict) and c.get("value"):
                        html_blobs.append(c["value"])
            for blob in html_blobs:
                for img_match in re.findall(r"""<img[^>]+src=["']([^"']+)["']""", blob, re.IGNORECASE):
                    img_match = img_match.strip()
                    if img_match.startswith(("http://", "https://")):
                        lowered = img_match.lower()
                        if not any(skip in lowered for skip in ("1x1", "pixel", "beacon", "tracking", "avatar", "emoji", "feedburner", "doubleclick")):
                            if img_match not in image_candidates:
                                image_candidates.append(img_match)

            text = _plain_text(content_text)
            entries.append({
                "title": title[:1020],
                "url": link[:2040],
                "publisher_name": publisher_name[:255] if publisher_name else None,
                "external_id": str(guid)[:500] if guid else None,
                "author": author[:500] if author else None,
                "published_at": published,
                "description": _plain_text(summary)[: settings.MAX_CONTENT_LENGTH] if summary else None,
                "content_excerpt": text[: settings.MAX_CONTENT_LENGTH] if text else None,
                "robots_allowed": page_allowed,
                "image_candidates": image_candidates,
            })
        result["entries"] = entries
    except Exception as e:
        result["error"] = f"Parse failure: {str(e)[:300]}"

    return result
