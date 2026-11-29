from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from morning_signal.collect import make_client
from morning_signal.config import SmtpSettings, SourcesFile
from morning_signal.pipeline import RunOptions, run
from tests.conftest import NOW, valid_briefing_dict

PROFILE = "PROFILE-SENTINEL-do-not-leak"


def _client(fixtures_dir: Path) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=(fixtures_dir / "hn.json").read_bytes())

    return make_client(httpx.MockTransport(handler))


SOURCES = SourcesFile.model_validate(
    {"sources": [{"kind": "hn", "keywords": ["LLM", "AI"], "min_points": 50}]}
)


class Runner:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def __call__(self, prompt: str) -> dict[str, Any]:
        self.prompts.append(prompt)
        return valid_briefing_dict()


class Sent:
    messages: list[Any] = []  # noqa: RUF012


def _smtp_factory(*_: Any) -> Any:
    class _S:
        def __enter__(self) -> _S:
            return self

        def __exit__(self, *a: Any) -> None:
            return None

        def login(self, *a: Any) -> None:
            return None

        def send_message(self, msg: Any) -> None:
            Sent.messages.append(msg)

    return _S()


@pytest.fixture
def opts(tmp_path: Path, fixtures_dir: Path, monkeypatch: pytest.MonkeyPatch) -> RunOptions:
    monkeypatch.setenv("PROFILE_MD", PROFILE)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    Sent.messages.clear()
    return RunOptions(
        now=NOW,
        runner=Runner(),
        client=_client(fixtures_dir),
        archive_dir=tmp_path / "archive",
        out_dir=tmp_path / "out",
        smtp=SmtpSettings(user="bot@example.com", app_password="x", recipient="you@example.com"),
        smtp_factory=_smtp_factory,
        sources=SOURCES,
        force=True,
    )


def test_full_run_sends_and_archives_only_public_fields(opts: RunOptions, tmp_path: Path) -> None:
    assert run(opts) == 0
    assert len(Sent.messages) == 1
    lines = (opts.archive_dir / "sent.jsonl").read_text().splitlines()
    assert len(lines) == 1
    assert set(json.loads(lines[0])) == {"date", "headline", "url", "source"}
    md = next(opts.archive_dir.glob("*/*.md")).read_text()
    briefing = valid_briefing_dict()
    for private in ("why_you", "takeaway"):
        assert str(briefing[private]) not in md
    assert "table stakes" not in md


def test_profile_reaches_prompt_but_never_logs_or_summary(
    opts: RunOptions, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(opts) == 0
    assert isinstance(opts.runner, Runner)
    assert PROFILE in opts.runner.prompts[0]
    captured = capsys.readouterr()
    assert PROFILE not in captured.err + captured.out
    summary = (tmp_path / "summary.md").read_text()
    assert PROFILE not in summary
    assert str(valid_briefing_dict()["why_you"]) not in summary
    assert "Why MCP servers" in summary  # public headline is fine


def test_dry_run_writes_out_and_does_not_send_or_archive(opts: RunOptions) -> None:
    opts.dry_run = True
    assert run(opts) == 0
    assert (opts.out_dir / "email.html").exists()
    assert (opts.out_dir / "email.txt").read_text().startswith("Subject: ☀️ ")
    assert Sent.messages == []
    assert not (opts.archive_dir / "sent.jsonl").exists()


def test_second_run_same_day_is_skipped(opts: RunOptions) -> None:
    assert run(opts) == 0
    opts.force = False
    assert run(opts) == 0
    assert len(Sent.messages) == 1


def test_api_key_fails_run(opts: RunOptions, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-x")
    assert run(opts) == 1
    assert Sent.messages == []


def test_missing_profile_fails_run(opts: RunOptions, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PROFILE_MD")
    monkeypatch.setattr("morning_signal.config.LOCAL_PROFILE_PATH", Path("/nonexistent"))
    assert run(opts) == 1
