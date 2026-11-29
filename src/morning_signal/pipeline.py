"""collect → rank+write → validate → render → send → archive."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import httpx

from morning_signal import archive, config, guard
from morning_signal.collect import collect_all, make_client
from morning_signal.config import SmtpSettings, SourcesFile
from morning_signal.llm import (
    ClaudeRunner,
    assert_no_api_key,
    build_prompt,
    claude_cli_runner,
    generate_briefing,
)
from morning_signal.log import log, reset_timings, stage, timings
from morning_signal.render import render
from morning_signal.send import SmtpFactory, send


@dataclass
class RunReport:
    """Public-only facts for $GITHUB_STEP_SUMMARY. Never put personalized content here."""

    status: str = "started"
    guard_reason: str = ""
    sources_ok: list[str] = field(default_factory=list)
    sources_failed: list[str] = field(default_factory=list)
    candidates: int = 0
    headline: str = ""
    url: str = ""


@dataclass
class RunOptions:
    dry_run: bool = False
    force: bool = False
    now: datetime | None = None
    runner: ClaudeRunner | None = None
    client: httpx.Client | None = None
    archive_dir: Path = config.ARCHIVE_DIR
    out_dir: Path = config.OUT_DIR
    smtp: SmtpSettings | None = None
    sources: SourcesFile | None = None
    smtp_factory: SmtpFactory | None = None


def write_step_summary(report: RunReport) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    rows = "\n".join(f"| {name} | {secs:.1f}s |" for name, secs in timings().items())
    failed = ", ".join(report.sources_failed) or "none"
    lines = [
        "## ☀️ morning-signal",
        "",
        f"**Status:** {report.status}"
        + (f" ({report.guard_reason})" if report.guard_reason else ""),
        "",
    ]
    if report.headline:
        lines += [f"**Chosen:** [{report.headline}]({report.url})", ""]
    if report.sources_ok or report.sources_failed:
        lines += [
            f"**Sources:** {len(report.sources_ok)} ok, {len(report.sources_failed)} failed "
            f"(failed: {failed}) · **Candidates:** {report.candidates}",
            "",
        ]
    if rows:
        lines += ["| Stage | Time |", "|---|---|", rows, ""]
    with Path(path).open("a", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def run(opts: RunOptions) -> int:
    reset_timings()
    report = RunReport()
    try:
        return _run(opts, report)
    except Exception as exc:
        report.status = "failed"
        log("run_failed", level="error", error_type=type(exc).__name__, error=str(exc)[:500])
        return 1
    finally:
        write_step_summary(report)


def _run(opts: RunOptions, report: RunReport) -> int:
    assert_no_api_key()
    now = opts.now or datetime.now(UTC)
    sent_log = opts.archive_dir / "sent.jsonl"
    entries = archive.read_entries(sent_log)

    decision = guard.check(now, entries, force=opts.force)
    report.guard_reason = decision.reason
    log("guard", proceed=decision.proceed, reason=decision.reason)
    if not decision.proceed:
        report.status = "skipped"
        return 0

    profile = config.load_profile()  # never logged

    with stage("collect"):
        client = opts.client or make_client()
        result = collect_all(
            client, opts.sources or config.load_sources(), now, archive.sent_urls(entries)
        )
    report.sources_ok, report.sources_failed = result.ok_sources, result.failed_sources
    report.candidates = len(result.candidates)
    if not result.candidates:
        raise RuntimeError("No fresh candidates after dedupe")

    with stage("rank_and_write"):
        prompt = build_prompt(
            config.PROMPT_PATH.read_text(encoding="utf-8"),
            profile,
            result.candidates,
            archive.recent_headlines(entries),
            decision.local_date,
        )
        briefing = generate_briefing(
            prompt,
            result.candidates,
            opts.runner or claude_cli_runner(model=os.environ.get("MORNING_SIGNAL_MODEL") or None),
        )
    report.headline, report.url = briefing.headline, str(briefing.url)
    log("chosen", headline=briefing.headline, url=str(briefing.url), source=briefing.source)

    with stage("render"):
        email = render(briefing, decision.local_date, len(result.candidates))

    if opts.dry_run:
        # out/ is gitignored: personalized content stays on this machine.
        opts.out_dir.mkdir(parents=True, exist_ok=True)
        (opts.out_dir / "email.html").write_text(email.html, encoding="utf-8")
        (opts.out_dir / "email.txt").write_text(
            f"Subject: {email.subject}\n\n{email.text}", "utf-8"
        )
        (opts.out_dir / "briefing.json").write_text(
            json.dumps(briefing.model_dump(mode="json"), indent=2, ensure_ascii=False), "utf-8"
        )
        log("dry_run_written", dir=str(opts.out_dir))
        report.status = "dry-run"
        return 0

    with stage("send"):
        send(
            email,
            opts.smtp or config.load_smtp_settings(require_credentials=True),
            opts.smtp_factory,
        )
    log("email_sent")

    with stage("archive"):
        md_path = archive.append(archive.to_entry(briefing, decision.local_date), opts.archive_dir)
    log("archived", path=str(md_path))
    report.status = "sent"
    return 0
