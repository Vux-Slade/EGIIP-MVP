"""
robots.txt respect for collection.
Caches results briefly per host.
"""
import logging
import time
from typing import Dict, Tuple
from urllib.parse import urlparse, urljoin
from urllib.robotparser import RobotFileParser

from app.services.collection.ssrf import is_url_ssrf_safe, safe_http_get

logger = logging.getLogger("egiip.robots")

# host -> (RobotFileParser or None, expiry_ts)
_CACHE: Dict[str, Tuple[object, float]] = {}
_CACHE_TTL = 3600.0
_USER_AGENT = "EGIIP-Bot"


def _get_parser(host: str, scheme: str = "https") -> object:
    now = time.time()
    cached = _CACHE.get(host)
    if cached and cached[1] > now:
        return cached[0]

    robots_url = f"{scheme}://{host}/robots.txt"
    ok, reason = is_url_ssrf_safe(robots_url, resolve_dns=True)
    rp = RobotFileParser()
    rp.set_url(robots_url)

    if not ok:
        # If we cannot safely fetch robots, be conservative: disallow
        logger.warning("Cannot safely fetch robots.txt for %s: %s", host, reason)
        _CACHE[host] = (None, now + _CACHE_TTL)
        return None

    try:
        resp, err = safe_http_get(robots_url, timeout=10.0, max_bytes=100_000)
        if err or resp is None or resp.status_code >= 500:
            logger.warning("robots.txt unavailable for %s; denying collection", host)
            _CACHE[host] = (None, now + 300)
            return None
        if resp.status_code == 404:
            rp.parse([])
            _CACHE[host] = (rp, now + _CACHE_TTL)
            return rp
        if resp.status_code >= 400:
            logger.warning("robots.txt returned HTTP %s for %s; denying collection", resp.status_code, host)
            _CACHE[host] = (None, now + 300)
            return None
        text = resp.text if hasattr(resp, "text") else resp.content.decode("utf-8", errors="replace")
        rp.parse(text.splitlines())
        _CACHE[host] = (rp, now + _CACHE_TTL)
        return rp
    except Exception as e:
        logger.warning("robots.txt fetch failed for %s: %s", host, e)
        _CACHE[host] = (None, now + 300)
        return None


def can_fetch(url: str, user_agent: str = _USER_AGENT) -> Tuple[bool, str]:
    """
    Check whether user_agent may fetch url per robots.txt.
    Returns (allowed, reason).
    """
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if not host:
            return False, "no host"
        scheme = parsed.scheme or "https"
        rp = _get_parser(host, scheme)
        if rp is None:
            # Conservative: if robots unavailable after SSRF issues, deny
            return False, "robots unavailable (denied)"
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        allowed = rp.can_fetch(user_agent, path)
        return allowed, "allowed" if allowed else "disallowed by robots.txt"
    except Exception as e:
        return False, f"robots check error: {e}"
