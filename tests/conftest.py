from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"

# 2026-03-10 07:00 UTC; fixtures are dated relative to this.
NOW = datetime(2026, 3, 10, 7, 0, tzinfo=UTC)


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


def valid_briefing_dict(url: str = "https://example.com/mcp-agents") -> dict[str, object]:
    return {
        "headline": "Why MCP servers need evals before they need features",
        "url": url,
        "source": "Hacker News",
        "why_you": "It connects directly to the user's work on agents. It is practical.",
        "summary": " ".join(["word"] * 220),
        "takeaway": "Write three eval cases for one tool this week.",
        "also_worth_a_look": [
            {"title": "Evals", "url": "https://example.com/evals", "one_liner": "Good read."}
        ],
        "english_corner": [
            {
                "term": "table stakes",
                "meaning": "the minimum",
                "example": "Evals are table stakes.",
            },
            {"term": "move the needle", "meaning": "matter", "example": "It moved the needle."},
            {"term": "under the hood", "meaning": "internally", "example": "Under the hood..."},
        ],
    }
