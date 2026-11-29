"""Hugging Face Daily Papers (JSON API), ranked by community upvotes."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx

from morning_signal.collect._text import clean_summary
from morning_signal.config import HFPapersSource
from morning_signal.models import Candidate


def parse_hf_papers(
    payload: list[dict[str, Any]], cfg: HFPapersSource, since: datetime
) -> list[Candidate]:
    ranked: list[tuple[int, Candidate]] = []
    for item in payload:
        paper = item.get("paper") or {}
        paper_id = paper.get("id")
        title = (item.get("title") or paper.get("title") or "").strip()
        # submittedOnDailyAt = when it hit Daily Papers; publishedAt is the (older) arXiv date.
        published_raw = paper.get("submittedOnDailyAt") or item.get("publishedAt")
        if not paper_id or not title or not published_raw:
            continue
        published = datetime.fromisoformat(str(published_raw).replace("Z", "+00:00"))
        if published < since:
            continue
        upvotes = int(paper.get("upvotes") or 0)
        ranked.append(
            (
                upvotes,
                Candidate(
                    title=title,
                    url=f"https://huggingface.co/papers/{paper_id}",
                    source=cfg.name,
                    published_at=published,
                    summary=clean_summary(
                        f"{upvotes} upvotes. {item.get('summary') or paper.get('summary') or ''}"
                    ),
                ),
            )
        )
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return [candidate for _, candidate in ranked[: cfg.limit]]


def fetch_hf_papers(client: httpx.Client, cfg: HFPapersSource, since: datetime) -> list[Candidate]:
    response = client.get(cfg.url)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, list):
        raise ValueError("Unexpected Daily Papers payload shape")
    return parse_hf_papers(payload, cfg, since)
