"""Select publisher-supplied media URLs; never download or mirror article assets."""
import logging
from typing import Iterable, Optional, Tuple
from urllib.parse import urlparse

from app.services.collection.ssrf import is_url_ssrf_safe

logger = logging.getLogger("egiip.agents.media")


def select_image(candidates: Iterable[Optional[str]], attribution: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    for candidate in candidates:
        if not candidate:
            continue
        url = candidate.strip()
        if len(url) > 2048:
            continue
        safe, reason = is_url_ssrf_safe(url, resolve_dns=True)
        if not safe:
            logger.info("Skipping unsafe publisher image URL (%s): %s", reason, url[:200])
            continue
        host = urlparse(url).hostname or "publisher"
        return url, attribution or host
    return None, None
