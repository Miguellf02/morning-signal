from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import httpx
import pytest

from morning_signal.collect import AllSourcesFailedError, collect_all, make_client
from morning_signal.collect.feeds import parse_feed
from morning_signal.collect.hf_papers import parse_hf_papers
from morning_signal.collect.hn import parse_hn
from morning_signal.config import FeedSource, HFPapersSource, HNSource, SourcesFile
from tests.conftest import NOW

SINCE = NOW - timedelta(hours=36)
HN_CFG = HNSource(kind="hn", keywords=["LLM", "agents", "AI", "evals"], min_points=50, limit=10)


def test_hn_filters_keywords_points_and_age(fixtures_dir: Path) -> None:
    payload = json.loads((fixtures_dir / "hn.json").read_text())
    items = parse_hn(payload, HN_CFG, SINCE)
    titles = [c.title for c in items]
    assert titles == [
        "Building reliable LLM agents with MCP",
        "Evals are the new unit tests for AI",
    ]
    # Text posts fall back to the HN discussion URL.
    assert items[1].url == "https://news.ycombinator.com/item?id=3"
    assert all(c.source == "Hacker News" for c in items)


def test_hn_keyword_is_word_boundary(fixtures_dir: Path) -> None:
    payload = json.loads((fixtures_dir / "hn.json").read_text())
    # "AI" must not match "Maintaining".
    assert "Maintaining a plain old library" not in [
        c.title for c in parse_hn(payload, HN_CFG, SINCE)
    ]


def test_rss_parses_recent_dated_entries(fixtures_dir: Path) -> None:
    cfg = FeedSource(kind="rss", name="Example", url="https://x", limit=5)
    items = parse_feed((fixtures_dir / "feed_rss.xml").read_bytes(), cfg, SINCE)
    assert [c.title for c in items] == ["How we evaluate tool-using agents", "Second fresh post"]
    assert items[0].summary == "A deep dive into agent evals."


def test_rss_respects_limit(fixtures_dir: Path) -> None:
    cfg = FeedSource(kind="rss", name="Example", url="https://x", limit=1)
    assert len(parse_feed((fixtures_dir / "feed_rss.xml").read_bytes(), cfg, SINCE)) == 1


def test_atom_feed(fixtures_dir: Path) -> None:
    cfg = FeedSource(kind="rss", name="Atom", url="https://x")
    items = parse_feed((fixtures_dir / "feed_atom.xml").read_bytes(), cfg, SINCE)
    assert items[0].url == "https://atom.example.com/structured"


def test_hf_papers_ranked_by_upvotes_and_recent(fixtures_dir: Path) -> None:
    cfg = HFPapersSource(kind="hf_papers", limit=3)
    items = parse_hf_papers(json.loads((fixtures_dir / "hf_papers.json").read_text()), cfg, SINCE)
    assert [c.title for c in items] == ["AgentBench 2", "Tiny Paper"]
    assert items[0].url == "https://huggingface.co/papers/2603.00001"


def _routes(fixtures_dir: Path, fail: set[str]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if host in fail:
            return httpx.Response(503)
        if host == "hn.algolia.com":
            return httpx.Response(200, content=(fixtures_dir / "hn.json").read_bytes())
        if host == "rss.example.com":
            return httpx.Response(200, content=(fixtures_dir / "feed_rss.xml").read_bytes())
        if host == "huggingface.co":
            return httpx.Response(200, content=(fixtures_dir / "hf_papers.json").read_bytes())
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def _config() -> SourcesFile:
    return SourcesFile.model_validate(
        {
            "lookback_hours": 36,
            "max_candidates": 3,
            "sources": [
                HN_CFG.model_dump(),
                {"kind": "rss", "name": "Blog", "url": "https://rss.example.com/feed"},
                {"kind": "hf_papers"},
            ],
        }
    )


def test_collect_all_one_source_failing_does_not_stop_others(fixtures_dir: Path) -> None:
    client = make_client(_routes(fixtures_dir, fail={"rss.example.com"}))
    result = collect_all(client, _config(), NOW, already_sent_urls=set())
    assert result.failed_sources == ["Blog"]
    assert set(result.ok_sources) == {"Hacker News", "Hugging Face Daily Papers"}
    assert len(result.candidates) == 3  # capped by max_candidates
    dates = [c.published_at for c in result.candidates]
    assert dates == sorted(dates, reverse=True)


def test_collect_all_dedupes_against_archive(fixtures_dir: Path) -> None:
    client = make_client(_routes(fixtures_dir, fail=set()))
    result = collect_all(
        client, _config(), NOW, already_sent_urls={"https://example.com/mcp-agents/"}
    )
    assert "https://example.com/mcp-agents" not in [c.url for c in result.candidates]


def test_collect_all_raises_when_every_source_fails(fixtures_dir: Path) -> None:
    client = make_client(
        _routes(fixtures_dir, fail={"hn.algolia.com", "rss.example.com", "huggingface.co"})
    )
    with pytest.raises(AllSourcesFailedError):
        collect_all(client, _config(), NOW, already_sent_urls=set())
