"""Render a Briefing into a mobile-friendly HTML email (inline CSS) + plain-text fallback."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from morning_signal.models import Briefing

_TEMPLATES = Path(__file__).parent / "templates"
_ENV = Environment(
    loader=FileSystemLoader(_TEMPLATES),
    autoescape=select_autoescape(enabled_extensions=("html.j2",), default=False),
    undefined=StrictUndefined,
    keep_trailing_newline=True,
)


@dataclass(frozen=True)
class RenderedEmail:
    subject: str
    html: str
    text: str


def subject_for(briefing: Briefing) -> str:
    return f"☀️ {briefing.headline}"


def _paragraphs(summary: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"\n\s*\n", summary) if p.strip()]
    return parts or [summary.strip()]


def render(briefing: Briefing, day: date, n_candidates: int) -> RenderedEmail:
    ctx = {
        "b": briefing,
        "day": f"{day:%A, %d %B %Y}",
        "paragraphs": _paragraphs(briefing.summary),
        "n_candidates": n_candidates,
    }
    return RenderedEmail(
        subject=subject_for(briefing),
        html=_ENV.get_template("email.html.j2").render(**ctx),
        text=_ENV.get_template("email.txt.j2").render(**ctx),
    )
