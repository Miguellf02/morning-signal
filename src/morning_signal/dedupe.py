"""URL normalization and de-duplication."""

from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from morning_signal.models import Candidate

_TRACKING_PREFIXES = ("utm_", "ref", "source", "fbclid", "gclid", "mc_")


def normalize_url(url: str) -> str:
    """Canonical form used only for comparison (never for display)."""
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")
    path = parts.path.rstrip("/") or "/"
    query = urlencode(
        sorted(
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if not k.lower().startswith(_TRACKING_PREFIXES)
        )
    )
    return urlunsplit(("https", host, path, query, ""))


def dedupe(candidates: list[Candidate], already_sent: set[str]) -> list[Candidate]:
    """Drop repeats within this batch and anything already emailed. First one wins."""
    seen = {normalize_url(u) for u in already_sent}
    unique: list[Candidate] = []
    for candidate in candidates:
        key = normalize_url(candidate.url)
        if key in seen:
            continue
        seen.add(key)
        unique.append(candidate)
    return unique
