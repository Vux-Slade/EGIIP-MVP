"""
Full-text extraction with trafilatura, with stored excerpt limit.
"""
import logging
import re
import html as html_lib
from typing import Optional, Dict, Any
from urllib.parse import urljoin, urlparse

from app.core.config import settings
from app.services.collection.ssrf import safe_http_get, is_url_ssrf_safe
from app.services.collection.robots import can_fetch

logger = logging.getLogger("egiip.extract")

try:
    import trafilatura
    TRAFILATURA_AVAILABLE = True
except ImportError:
    TRAFILATURA_AVAILABLE = False
    logger.warning("trafilatura not installed; extraction will use feed content only")


def extract_article_content(
    url: str,
    *,
    existing_html: Optional[str] = None,
    max_excerpt: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Extract main text from a page URL or provided HTML.
    Respects SSRF and robots.txt. Returns excerpt capped to max_excerpt.
    """
    max_excerpt = max_excerpt or settings.MAX_CONTENT_LENGTH
    result: Dict[str, Any] = {
        "text": None,
        "excerpt": None,
        "title": None,
        "author": None,
        "date": None,
        "image_url": None,
        "image_attribution": None,
        "error": None,
        "method": None,
    }

    ok, reason = is_url_ssrf_safe(url, resolve_dns=True)
    if not ok:
        result["error"] = f"SSRF: {reason}"
        return result

    allowed, robots_reason = can_fetch(url)
    if not allowed:
        result["error"] = f"robots: {robots_reason}"
        return result

    html = existing_html
    if not html:
        resp, err = safe_http_get(
            url,
            timeout=settings.COLLECTION_TIMEOUT_SECONDS,
            max_bytes=2_000_000,
            user_agent=settings.COLLECTION_USER_AGENT,
            respect_robots=True,
        )
        if err or resp is None:
            result["error"] = err or "fetch failed"
            return result
        if resp.status_code >= 400:
            result["error"] = f"HTTP {resp.status_code}"
            return result
        html = resp.text if hasattr(resp, "text") else resp.content.decode("utf-8", errors="replace")

    if html:
        image_match = re.search(
            r"""<meta[^>]+(?:property|name)\s*=\s*["'](?:og:image|twitter:image|thumbnail)["'][^>]+content\s*=\s*["']([^"']+)["']""",
            html,
            re.IGNORECASE,
        ) or re.search(
            r"""<meta[^>]+content\s*=\s*["']([^"']+)["'][^>]+(?:property|name)\s*=\s*["'](?:og:image|twitter:image|thumbnail)["']""",
            html,
            re.IGNORECASE,
        ) or re.search(
            r"""<link[^>]+rel\s*=\s*["']image_src["'][^>]+href\s*=\s*["']([^"']+)["']""",
            html,
            re.IGNORECASE,
        )
        if image_match:
            result["image_url"] = urljoin(url, html_lib.unescape(image_match.group(1).strip()))
            result["image_attribution"] = urlparse(url).hostname

    if TRAFILATURA_AVAILABLE and html:
        try:
            downloaded = html
            meta = trafilatura.extract(
                downloaded,
                include_comments=False,
                include_tables=False,
                favor_precision=True,
                output_format="txt",
            )
            # Metadata
            metadata = trafilatura.extract_metadata(downloaded)
            if metadata:
                result["title"] = metadata.title
                result["author"] = metadata.author
                result["date"] = metadata.date
            text = meta or ""
            result["text"] = text
            result["excerpt"] = text[:max_excerpt] if text else None
            result["method"] = "trafilatura"
            return result
        except Exception as e:
            logger.warning("trafilatura failed for %s: %s", url, e)
            result["error"] = f"trafilatura: {e}"

    # Fallback: strip tags roughly
    if html:
        text = re.sub(r"(?is)<script[^>]*>.*?</script>", " ", html)
        text = re.sub(r"(?is)<style[^>]*>.*?</style>", " ", text)
        text = re.sub(r"(?is)<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        result["text"] = text
        result["excerpt"] = text[:max_excerpt]
        result["method"] = "regex_fallback"
        result["error"] = None
    return result
