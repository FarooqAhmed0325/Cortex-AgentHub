"""SSRF protection for network-capable tools."""

import ipaddress
import socket
from urllib.parse import urlparse


class UrlNotAllowed(Exception):
    pass


def _is_public(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    return not (
        addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_multicast
        or addr.is_reserved or addr.is_unspecified
    )


def validate_url(url: str, allowed_domains: list[str]) -> str:
    """Return the URL if it is https, on the allowlist, and resolves only to public addresses."""
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise UrlNotAllowed("Only https:// URLs are allowed")
    host = (parsed.hostname or "").lower()
    if not host or parsed.username or parsed.password:
        raise UrlNotAllowed("URL must have a host and no embedded credentials")
    allowed = [d.lower().lstrip(".") for d in allowed_domains if d.strip()]
    if not any(host == d or host.endswith("." + d) for d in allowed):
        raise UrlNotAllowed(
            f"Domain '{host}' is not on this tool's allowlist"
            + ("" if allowed else " (no domains are allowed yet; a Designer must add some in Tools)")
        )
    try:
        literal = ipaddress.ip_address(host)
        addresses = [str(literal)]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, parsed.port or 443, proto=socket.IPPROTO_TCP)
        except socket.gaierror as exc:
            raise UrlNotAllowed(f"Cannot resolve host '{host}'") from exc
        addresses = [info[4][0] for info in infos]
    if not addresses or not all(_is_public(a) for a in addresses):
        raise UrlNotAllowed("Host resolves to a non-public address")
    return url
