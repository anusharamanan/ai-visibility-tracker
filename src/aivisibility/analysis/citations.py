"""Domain-citation matching: compare a provider's citation URLs (and, as a
fallback, inline domain-looking substrings in the raw text) against each
brand's domain."""

from __future__ import annotations

import re
from urllib.parse import urlparse

from ..config_loader import Brand

_DOMAIN_LIKE_RE = re.compile(r"\b([a-z0-9-]+(?:\.[a-z0-9-]+)+)\b", re.IGNORECASE)


def _normalize_domain(value: str) -> str:
    value = value.strip().lower()
    if "://" not in value:
        value = f"https://{value}"
    parsed = urlparse(value)
    host = parsed.netloc or parsed.path
    host = host.split(":")[0]
    if host.startswith("www."):
        host = host[len("www.") :]
    return host.rstrip("/")


def is_domain_cited(brand: Brand, citations: list[str] | None, raw_text: str | None) -> bool:
    brand_domain = _normalize_domain(brand.domain)

    for citation in citations or []:
        if _normalize_domain(citation) == brand_domain:
            return True

    for candidate in _DOMAIN_LIKE_RE.findall(raw_text or ""):
        if _normalize_domain(candidate) == brand_domain:
            return True

    return False
