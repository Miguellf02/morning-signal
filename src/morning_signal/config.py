"""Runtime configuration: paths, sources and secrets from the environment."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, Field

REPO_ROOT = Path(__file__).resolve().parents[2]
ARCHIVE_DIR = REPO_ROOT / "archive"
SENT_LOG = ARCHIVE_DIR / "sent.jsonl"
OUT_DIR = REPO_ROOT / "out"
PROMPT_PATH = REPO_ROOT / "prompts" / "rank_and_write.md"
SOURCES_PATH = REPO_ROOT / "sources.yaml"
LOCAL_PROFILE_PATH = REPO_ROOT / "profile.local.md"


class HNSource(BaseModel):
    kind: Literal["hn"]
    name: str = "Hacker News"
    keywords: list[str]
    min_points: int = 50
    limit: int = 10


class FeedSource(BaseModel):
    kind: Literal["rss"]
    name: str
    url: str
    limit: int = 5


class HFPapersSource(BaseModel):
    kind: Literal["hf_papers"]
    name: str = "Hugging Face Daily Papers"
    url: str = "https://huggingface.co/api/daily_papers"
    limit: int = 3


SourceConfig = Annotated[HNSource | FeedSource | HFPapersSource, Field(discriminator="kind")]


class SourcesFile(BaseModel):
    lookback_hours: int = 36
    max_candidates: int = 40
    sources: list[SourceConfig]


def load_sources(path: Path = SOURCES_PATH) -> SourcesFile:
    return SourcesFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


class ProfileMissingError(RuntimeError):
    pass


def load_profile() -> str:
    """Profile comes from the PROFILE_MD secret in CI, or profile.local.md locally."""
    env_profile = os.environ.get("PROFILE_MD", "").strip()
    if env_profile:
        return env_profile
    if LOCAL_PROFILE_PATH.exists():
        text = LOCAL_PROFILE_PATH.read_text(encoding="utf-8").strip()
        if text:
            return text
    raise ProfileMissingError(
        "No profile found: set the PROFILE_MD env var or create profile.local.md "
        "(see profile.example.md)."
    )


class SmtpSettings(BaseModel):
    user: str
    app_password: str
    recipient: str
    host: str = "smtp.gmail.com"
    port: int = 465


def load_smtp_settings(*, require_credentials: bool) -> SmtpSettings:
    user = os.environ.get("GMAIL_USER", "")
    password = os.environ.get("GMAIL_APP_PASSWORD", "")
    recipient = os.environ.get("RECIPIENT_EMAIL", "") or user
    if require_credentials:
        missing = [
            name
            for name, value in (
                ("GMAIL_USER", user),
                ("GMAIL_APP_PASSWORD", password),
                ("RECIPIENT_EMAIL", recipient),
            )
            if not value
        ]
        if missing:
            raise RuntimeError(f"Missing required env vars: {', '.join(missing)}")
    return SmtpSettings(
        user=user or "you@example.com",
        app_password=password,
        recipient=recipient or "you@example.com",
    )
