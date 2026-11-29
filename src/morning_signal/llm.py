"""Rank + write via Claude Code headless (`claude -p`), authenticated by subscription OAuth.

Privacy: the prompt contains the reader's profile and the output is personalized, so
neither is ever logged. Only metadata (turns, durations, error locations) is logged.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from morning_signal.log import log
from morning_signal.models import Briefing, Candidate

ClaudeRunner = Callable[[str], dict[str, Any]]

# Secrets claude doesn't need. ANTHROPIC_API_KEY is stripped so it can never win the
# auth precedence over CLAUDE_CODE_OAUTH_TOKEN (and is refused outright below).
_STRIP_ENV = ("ANTHROPIC_API_KEY", "GMAIL_APP_PASSWORD", "GMAIL_USER", "PROFILE_MD")


class ApiKeyForbiddenError(RuntimeError):
    pass


class ClaudeCallError(RuntimeError):
    pass


class BriefingInvalidError(RuntimeError):
    pass


def assert_no_api_key() -> None:
    if os.environ.get("ANTHROPIC_API_KEY"):
        raise ApiKeyForbiddenError(
            "ANTHROPIC_API_KEY is set. It would take precedence over CLAUDE_CODE_OAUTH_TOKEN "
            "and bill the paid API. Unset it; this project runs on subscription auth only."
        )


def briefing_json_schema() -> dict[str, Any]:
    return Briefing.model_json_schema()


def build_prompt(
    template: str,
    profile: str,
    candidates: list[Candidate],
    recent_headlines: list[str],
    today: date,
) -> str:
    candidates_json = json.dumps(
        [
            {
                "id": i,
                "title": c.title,
                "url": c.url,
                "source": c.source,
                "published_at": c.published_at.isoformat(),
                "summary": c.summary,
            }
            for i, c in enumerate(candidates, start=1)
        ],
        indent=1,
        ensure_ascii=False,
    )
    replacements = {
        "{{TODAY}}": today.isoformat(),
        "{{CANDIDATES}}": candidates_json,
        "{{RECENT_HEADLINES}}": "\n".join(f"- {h}" for h in recent_headlines) or "(none yet)",
        "{{SCHEMA}}": json.dumps(briefing_json_schema(), indent=1),
        # Profile last, so text inside it can never be mistaken for another placeholder.
        "{{PROFILE}}": profile,
    }
    prompt = template
    for key, value in replacements.items():
        prompt = prompt.replace(key, value)
    return prompt


def build_retry_prompt(original_prompt: str, bad_output: str, errors: str) -> str:
    return (
        f"{original_prompt}\n\n"
        "## Correction needed\n\n"
        "Your previous answer failed validation. Fix every error below and return the "
        "complete corrected JSON object. You may reuse what you already read; "
        "don't fetch pages again unless you need to.\n\n"
        f"<previous_answer>\n{bad_output}\n</previous_answer>\n\n"
        f"<validation_errors>\n{errors}\n</validation_errors>\n"
    )


def _extract_json(text: str) -> dict[str, Any]:
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else text[text.find("{") : text.rfind("}") + 1]
    data = json.loads(candidate)
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    return data


def parse_claude_envelope(stdout: str) -> dict[str, Any]:
    """Pull the briefing payload out of `claude -p --output-format json` output."""
    envelope = json.loads(stdout)
    if envelope.get("is_error") or envelope.get("subtype") != "success":
        raise ClaudeCallError(
            f"claude returned an error: subtype={envelope.get('subtype')!r} "
            f"api_error_status={envelope.get('api_error_status')!r}"
        )
    log("claude_meta", num_turns=envelope.get("num_turns"), duration_ms=envelope.get("duration_ms"))
    structured = envelope.get("structured_output")
    if isinstance(structured, dict):
        return structured
    return _extract_json(str(envelope.get("result", "")))


def claude_cli_runner(
    *,
    max_turns: int = 15,
    timeout_s: int = 540,
    model: str | None = None,
    claude_bin: str = "claude",
) -> ClaudeRunner:
    """Build a runner that shells out to Claude Code in a locked-down headless mode."""

    def run(prompt: str) -> dict[str, Any]:
        assert_no_api_key()
        cmd = [
            claude_bin,
            "-p",
            "--output-format",
            "json",
            "--json-schema",
            json.dumps(briefing_json_schema()),
            "--tools",
            "WebFetch",
            "--allowedTools",
            "WebFetch",
            "--disallowedTools",
            "mcp__*",
            "--permission-mode",
            "dontAsk",
            "--strict-mcp-config",
            "--setting-sources",
            "",
            "--no-session-persistence",
            "--max-turns",
            str(max_turns),
        ]
        if model:
            cmd += ["--model", model]
        env = {k: v for k, v in os.environ.items() if k not in _STRIP_ENV}
        # Empty working dir: no CLAUDE.md, no repo files, nothing to read but the prompt.
        with tempfile.TemporaryDirectory(prefix="morning-signal-") as workdir:
            try:
                proc = subprocess.run(
                    cmd,
                    input=prompt,
                    capture_output=True,
                    text=True,
                    timeout=timeout_s,
                    cwd=Path(workdir),
                    env=env,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise ClaudeCallError(f"claude timed out after {timeout_s}s") from exc
        if proc.returncode != 0:
            raise ClaudeCallError(f"claude exited {proc.returncode}: {proc.stderr.strip()[:300]}")
        return parse_claude_envelope(proc.stdout)

    return run


def _same_url(a: str, b: str) -> bool:
    from morning_signal.dedupe import normalize_url

    return normalize_url(a) == normalize_url(b)


def validate_briefing(payload: dict[str, Any], candidates: list[Candidate]) -> Briefing:
    """Schema validation plus a grounding check: the winner must be a real candidate."""
    briefing = Briefing.model_validate(payload)
    if not any(_same_url(str(briefing.url), c.url) for c in candidates):
        raise ValueError(
            f"url {briefing.url} is not one of the candidate URLs; copy it exactly from the list"
        )
    return briefing


def _describe_errors(exc: Exception) -> tuple[str, list[str]]:
    """Return (full text for the model, input-free locations safe to log)."""
    if isinstance(exc, ValidationError):
        details = exc.errors(include_input=False, include_url=False)
        full = "\n".join(f"- {'.'.join(map(str, e['loc']))}: {e['msg']}" for e in details)
        return full, [".".join(map(str, e["loc"])) or "<root>" for e in details]
    return f"- {exc}", [type(exc).__name__]


def generate_briefing(
    prompt: str,
    candidates: list[Candidate],
    runner: ClaudeRunner,
    *,
    max_attempts: int = 2,
) -> Briefing:
    """Call the model; on invalid output, retry once with the validation errors fed back."""
    current_prompt = prompt
    for attempt in range(1, max_attempts + 1):
        try:
            payload = runner(current_prompt)
        except (ClaudeCallError, ValueError) as exc:
            # Transient CLI/API failure or unparsable envelope: retry with the same prompt.
            log("claude_failed", level="warning", attempt=attempt, error=str(exc)[:300])
            continue
        try:
            briefing = validate_briefing(payload, candidates)
        except (ValidationError, ValueError) as exc:
            full_errors, safe_locs = _describe_errors(exc)
            log("briefing_invalid", level="warning", attempt=attempt, error_fields=safe_locs)
            current_prompt = build_retry_prompt(
                prompt, json.dumps(payload, ensure_ascii=False, indent=1), full_errors
            )
            continue
        log("briefing_valid", attempt=attempt)
        return briefing
    raise BriefingInvalidError(f"Briefing still invalid after {max_attempts} attempts")
