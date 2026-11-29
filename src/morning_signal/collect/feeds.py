"""Generic RSS/Atom collector (blogs, newsletters, arXiv)."""

from __future__ import annotations

import calendar
from datetime import UTC, datetime
from typing import Any

import feedparser
import httpx

from morning_signal.collect._text import clean_summary
from morning_signal.config import FeedSource
from morning_signal.models import Candidate


class FeedParseError(RuntimeError):
    pass


def _entry_datetime(entry: Any) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        parsed = entry.get(key)
        if parsed:
            return datetime.fromtimestamp(calendar.timegm(parsed), tz=UTC)
    return None


def parse_feed(content: bytes, cfg: FeedSource, since: datetime) -> list[Candidate]:
    parsed = feedparser.parse(content)
    if parsed.get("bozo") and not parsed.get("entries"):
        raise FeedParseError(f"Unparseable feed: {parsed.get('bozo_exception')!r}")
    items: list[Candidate] = []
    for entry in parsed.get("entries", []):
        published = _entry_datetime(entry)
        title = (entry.get("title") or "").strip()
        link = (entry.get("link") or "").strip()
        if published is None or published < since or not title or not link:
            continue
        items.append(
            Candidate(
                title=title,
                url=link,
                source=cfg.name,
                published_at=published,
                summary=clean_summary(entry.get("summary") or entry.get("description") or ""),
            )
        )
    items.sort(key=lambda c: c.published_at, reverse=True)
    return items[: cfg.limit]


def fetch_feed(client: httpx.Client, cfg: FeedSource, since: datetime) -> list[Candidate]:
    response = client.get(cfg.url)
    response.raise_for_status()
    return parse_feed(response.content, cfg, since)
