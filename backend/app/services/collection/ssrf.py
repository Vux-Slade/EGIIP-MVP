"""
SSRF-safe URL validation with DNS resolution, IP blocking,
redirect re-validation, and size/timeout caps.
"""
import ipaddress
import logging
import socket
import time
from typing import Optional, Set, Tuple
from urllib.parse import urlparse, urljoin

import httpx
import redis

from app.core.config import settings

logger = logging.getLogger("egiip.ssrf")

# Blocked networks (private, loopback, link-local, metadata, etc.)
BLOCKED_NETWORKS = [
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),  # CGNAT
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),  # link-local
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.0.0.0/24"),
    ipaddress.ip_network("192.0.2.0/24"),  # TEST-NET
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("198.18.0.0/15"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("224.0.0.0/4"),  # multicast
    ipaddress.ip_network("240.0.0.0/4"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),  # unique local
    ipaddress.ip_network("fe80::/10"),  # link-local v6
    ipaddress.ip_network("ff00::/8"),  # multicast v6
]

MAX_RESPONSE_BYTES = 2_000_000  # 2 MB hard cap for downloads
DEFAULT_TIMEOUT = 25.0
MAX_REDIRECTS = 5
_RATE_CLIENT = redis.Redis.from_url(
    settings.REDIS_URL,
    socket_connect_timeout=2,
    socket_timeout=2,
)


def _is_blocked_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return True
        for net in BLOCKED_NETWORKS:
            if ip in net:
                return True
        return False
    except ValueError:
        return True  # unparseable = block


def resolve_host_ips(hostname: str) -> Set[str]:
    """Resolve hostname to all A/AAAA addresses."""
    ips: Set[str] = set()
    try:
        infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
        for info in infos:
            addr = info[4][0]
            ips.add(addr)
    except socket.gaierror as e:
        logger.warning("DNS resolution failed for %s: %s", hostname, e)
    return ips


def is_url_ssrf_safe(url: str, *, resolve_dns: bool = True) -> Tuple[bool, str]:
    """
    Validate URL against SSRF.
    Returns (ok, reason).
    """
    try:
        parsed = urlparse(url)
    except Exception:
        return False, "unparseable url"

    if parsed.scheme not in ("http", "https"):
        return False, f"scheme not allowed: {parsed.scheme}"

    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, "missing hostname"

    # Block literal IPs that are private
    try:
        ipaddress.ip_address(host)
        if _is_blocked_ip(host):
            return False, f"blocked IP host: {host}"
    except ValueError:
        pass  # hostname, not IP

    # Block obvious hostnames
    blocked_names = {"localhost", "metadata.google.internal", "metadata", "kubernetes"}
    if host in blocked_names or host.endswith(".local") or host.endswith(".internal"):
        return False, f"blocked hostname: {host}"

    if resolve_dns:
        ips = resolve_host_ips(host)
        if not ips:
            return False, "DNS resolution failed or empty"
        for ip in ips:
            if _is_blocked_ip(ip):
                return False, f"resolves to blocked IP: {ip}"

    return True, "ok"


def safe_http_get(
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    max_bytes: int = MAX_RESPONSE_BYTES,
    user_agent: str = "EGIIP-Bot/1.0 (+research; respect robots)",
    headers: Optional[dict] = None,
    respect_robots: bool = False,
) -> Tuple[Optional[httpx.Response], Optional[str]]:
    """
    GET with SSRF checks, redirect re-validation, size and timeout caps.
    Returns (response, error_message).
    Does not follow redirects automatically — validates each hop.
    """
    current = url
    hdrs = {"User-Agent": user_agent, **(headers or {})}

    for hop in range(MAX_REDIRECTS + 1):
        ok, reason = is_url_ssrf_safe(current, resolve_dns=True)
        if not ok:
            return None, f"SSRF blocked at hop {hop}: {reason}"

        if respect_robots:
            from app.services.collection.robots import can_fetch

            allowed, robots_reason = can_fetch(current)
            if not allowed:
                return None, f"robots.txt blocked at hop {hop}: {robots_reason}"

        host = urlparse(current).hostname
        if host:
            interval_ms = int(settings.COLLECTION_RATE_LIMIT_SECONDS * 1000)
            if interval_ms > 0:
                rate_key = f"egiip:collection:last-request:{host.lower()}"
                while not _RATE_CLIENT.set(rate_key, "1", nx=True, px=interval_ms):
                    remaining_ms = _RATE_CLIENT.pttl(rate_key)
                    time.sleep(max(0.05, min(remaining_ms / 1000, interval_ms / 1000)))

        try:
            with httpx.Client(
                timeout=timeout,
                follow_redirects=False,
                max_redirects=0,
            ) as client:
                with client.stream("GET", current, headers=hdrs) as streamed:
                    if streamed.status_code in (301, 302, 303, 307, 308):
                        location = streamed.headers.get("location")
                        if not location:
                            return None, "redirect without Location"
                        current = urljoin(current, location)
                        continue

                    content_length = streamed.headers.get("content-length")
                    if content_length:
                        try:
                            if int(content_length) > max_bytes:
                                return None, f"content-length {content_length} exceeds max {max_bytes}"
                        except ValueError:
                            return None, "invalid content-length"

                    body = bytearray()
                    for chunk in streamed.iter_bytes(chunk_size=65536):
                        body.extend(chunk)
                        if len(body) > max_bytes:
                            return None, f"response body exceeds {max_bytes} bytes"

                    response_headers = dict(streamed.headers)
                    response_headers.pop("content-encoding", None)
                    response_headers["content-length"] = str(len(body))
                    return httpx.Response(
                        status_code=streamed.status_code,
                        headers=response_headers,
                        content=bytes(body),
                        request=streamed.request,
                    ), None

        except httpx.TimeoutException:
            return None, "timeout"
        except Exception as e:
            return None, str(e)[:300]

    return None, "too many redirects"
