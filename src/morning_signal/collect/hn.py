"""Hacker News via the Algolia search API."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

import httpx

from morning_signal.collect._text import clean_summary
from morning_signal.config import HNSource
from morning_signal.models import Candidate

ALGOLIA_URL = "https://hn.algolia.com/api/v1/search_by_date"


def _keyword_regex(keywords: list[str]) -> re.Pattern[str]:
    alternatives = "|".join(re.escape(k) for k in keywords)
    return re.compile(rf"\b(?:{alternatives})\b", re.IGNORECASE)


def parse_hn(payload: dict[str, Any], cfg: HNSource, since: datetime) -> list[Candidate]:
    pattern = _keyword_regex(cfg.keywords)
    hits: list[dict[str, Any]] = payload.get("hits", [])
    matched: list[tuple[int, Candidate]] = []
    for hit in hits:
        title = hit.get("title") or ""
        points = int(hit.get("points") or 0)
        created = datetime.fromtimestamp(int(hit.get("created_at_i", 0)), tz=UTC)
        if points < cfg.min_points or created < since or not pattern.search(title):
            continue
        object_id = hit.get("objectID", "")
        url = hit.get("url") or f"https://news.ycombinator.com/item?id={object_id}"
        matched.append(
            (
                points,
                Candidate(
                    title=title,
                    url=url,
                    source=cfg.name,
                    published_at=created,
                    summary=clean_summary(
                        f"{points} points, {hit.get('num_comments') or 0} comments on HN. "
                        f"Discussion: https://news.ycombinator.com/item?id={object_id}"
                    ),
                ),
            )
        )
    matched.sort(key=lambda pair: pair[0], reverse=True)
    return [candidate for _, candidate in matched[: cfg.limit]]


def fetch_hn(client: httpx.Client, cfg: HNSource, since: datetime) -> list[Candidate]:
    params = {
        "tags": "story",
        "numericFilters": f"created_at_i>{int(since.timestamp())},points>={cfg.min_points}",
        "hitsPerPage": "300",
    }
    response = client.get(ALGOLIA_URL, params=params)
    response.raise_for_status()
    return parse_hn(response.json(), cfg, since)
