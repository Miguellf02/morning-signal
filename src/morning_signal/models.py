"""Data models shared across the pipeline."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

HEADLINE_MAX_CHARS = 90
SUMMARY_MIN_WORDS = 150
SUMMARY_MAX_WORDS = 320


class Candidate(BaseModel):
    """A normalized news item produced by a collector."""

    model_config = ConfigDict(frozen=True)

    title: str
    url: str
    source: str
    published_at: datetime
    summary: str = ""


class Link(BaseModel):
    title: str
    url: HttpUrl
    one_liner: str


class Phrase(BaseModel):
    term: str
    meaning: str
    example: str


class Briefing(BaseModel):
    """The LLM's output. Validated strictly; anything off-spec triggers a retry."""

    model_config = ConfigDict(extra="forbid")

    headline: str = Field(min_length=1, max_length=HEADLINE_MAX_CHARS)
    url: HttpUrl
    source: str = Field(min_length=1)
    why_you: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    takeaway: str = Field(min_length=1)
    also_worth_a_look: list[Link] = Field(default_factory=list, max_length=2)
    english_corner: list[Phrase] = Field(min_length=3, max_length=3)

    @field_validator("summary")
    @classmethod
    def _summary_length(cls, value: str) -> str:
        words = len(value.split())
        if not SUMMARY_MIN_WORDS <= words <= SUMMARY_MAX_WORDS:
            raise ValueError(
                f"summary must be {SUMMARY_MIN_WORDS}-{SUMMARY_MAX_WORDS} words "
                f"(target 200-250), got {words}"
            )
        return value


class ArchiveEntry(BaseModel):
    """Public facts only. Never add personalized fields here."""

    model_config = ConfigDict(extra="forbid")

    date: date
    headline: str
    url: str
    source: str
