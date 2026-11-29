"""Deterministic, free collection of candidate news items."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import httpx

from morning_signal.collect.feeds import fetch_feed
from morning_signal.collect.hf_papers import fetch_hf_papers
from morning_signal.collect.hn import fetch_hn
from morning_signal.config import FeedSource, HFPapersSource, HNSource, SourceConfig, SourcesFile
from morning_signal.dedupe import dedupe
from morning_signal.log import log
from morning_signal.models import Candidate

USER_AGENT = "morning-signal/0.1 (+https://github.com/; daily AI briefing bot)"


class AllSourcesFailedError(RuntimeError):
    pass


@dataclass
class CollectResult:
    candidates: list[Candidate]
    ok_sources: list[str] = field(default_factory=list)
    failed_sources: list[str] = field(default_factory=list)


def make_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=httpx.Timeout(20.0),
        follow_redirects=True,
        transport=transport,
    )


def _fetch_one(client: httpx.Client, src: SourceConfig, since: datetime) -> list[Candidate]:
    fetchers: dict[type, Callable[..., list[Candidate]]] = {
        HNSource: fetch_hn,
        FeedSource: fetch_feed,
        HFPapersSource: fetch_hf_papers,
    }
    return fetchers[type(src)](client, src, since)


def collect_all(
    client: httpx.Client,
    config: SourcesFile,
    now: datetime,
    already_sent_urls: set[str],
) -> CollectResult:
    """Run every source independently; one failure never stops the others."""
    since = now - timedelta(hours=config.lookback_hours)
    result = CollectResult(candidates=[])
    gathered: list[Candidate] = []
    for src in config.sources:
        try:
            items = _fetch_one(client, src, since)
        except Exception as exc:
            result.failed_sources.append(src.name)
            log("source_failed", level="warning", source=src.name, error=repr(exc)[:300])
            continue
        result.ok_sources.append(src.name)
        log("source_ok", source=src.name, items=len(items))
        gathered.extend(items)

    if not result.ok_sources:
        raise AllSourcesFailedError("Every source failed; nothing to rank.")

    unique = dedupe(gathered, already_sent_urls)
    unique.sort(key=lambda c: c.published_at, reverse=True)
    result.candidates = unique[: config.max_candidates]
    log(
        "collect_done",
        gathered=len(gathered),
        unique=len(unique),
        kept=len(result.candidates),
    )
    return result
