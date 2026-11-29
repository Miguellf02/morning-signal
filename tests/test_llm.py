from __future__ import annotations

import json
from datetime import date
from typing import Any

import pytest

from morning_signal import config
from morning_signal.llm import (
    ApiKeyForbiddenError,
    BriefingInvalidError,
    ClaudeCallError,
    assert_no_api_key,
    build_prompt,
    generate_briefing,
    parse_claude_envelope,
)
from morning_signal.models import Candidate
from tests.conftest import NOW, valid_briefing_dict

CANDIDATES = [
    Candidate(
        title="Building reliable LLM agents with MCP",
        url="https://example.com/mcp-agents",
        source="Hacker News",
        published_at=NOW,
        summary="320 points",
    )
]


class FakeRunner:
    def __init__(self, outputs: list[dict[str, Any] | Exception]) -> None:
        self.outputs = outputs
        self.prompts: list[str] = []

    def __call__(self, prompt: str) -> dict[str, Any]:
        self.prompts.append(prompt)
        out = self.outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def test_prompt_template_has_only_profile_placeholder_and_no_profile_content() -> None:
    template = config.PROMPT_PATH.read_text()
    assert "{{PROFILE}}" in template
    assert "<profile>" in template


def test_build_prompt_injects_everything() -> None:
    template = config.PROMPT_PATH.read_text()
    prompt = build_prompt(
        template, "PROFILE-SENTINEL", CANDIDATES, ["Old headline"], date(2026, 3, 10)
    )
    assert "PROFILE-SENTINEL" in prompt
    assert "https://example.com/mcp-agents" in prompt
    assert "- Old headline" in prompt
    assert "2026-03-10" in prompt
    assert "{{" not in prompt


def test_profile_containing_placeholder_text_is_not_expanded() -> None:
    prompt = build_prompt("{{PROFILE}}|{{TODAY}}", "{{TODAY}}", [], [], date(2026, 3, 10))
    assert prompt == "{{TODAY}}|2026-03-10"


def test_valid_on_first_try() -> None:
    runner = FakeRunner([valid_briefing_dict()])
    briefing = generate_briefing("P", CANDIDATES, runner)
    assert briefing.headline.startswith("Why MCP")
    assert len(runner.prompts) == 1


def test_retry_feeds_validation_error_back() -> None:
    bad = valid_briefing_dict()
    bad["headline"] = "x" * 120
    runner = FakeRunner([bad, valid_briefing_dict()])
    generate_briefing("ORIGINAL", CANDIDATES, runner)
    assert len(runner.prompts) == 2
    retry = runner.prompts[1]
    assert retry.startswith("ORIGINAL")
    assert "headline" in retry and "validation" in retry.lower()


def test_url_not_in_candidates_triggers_retry() -> None:
    runner = FakeRunner(
        [valid_briefing_dict(url="https://hallucinated.example/x"), valid_briefing_dict()]
    )
    generate_briefing("P", CANDIDATES, runner)
    assert "not one of the candidate URLs" in runner.prompts[1]


def test_fails_after_second_invalid_output() -> None:
    bad = valid_briefing_dict()
    bad["english_corner"] = []
    with pytest.raises(BriefingInvalidError):
        generate_briefing("P", CANDIDATES, FakeRunner([bad, bad]))


def test_claude_error_is_retried_once() -> None:
    runner = FakeRunner([ClaudeCallError("boom"), valid_briefing_dict()])
    generate_briefing("P", CANDIDATES, runner)
    assert runner.prompts == ["P", "P"]


def test_parse_envelope_prefers_structured_output() -> None:
    env = {"type": "result", "subtype": "success", "is_error": False, "structured_output": {"a": 1}}
    assert parse_claude_envelope(json.dumps(env)) == {"a": 1}


def test_parse_envelope_falls_back_to_fenced_result() -> None:
    env = {"subtype": "success", "is_error": False, "result": 'Here:\n```json\n{"a": 2}\n```'}
    assert parse_claude_envelope(json.dumps(env)) == {"a": 2}


def test_parse_envelope_raises_on_error() -> None:
    env = {"subtype": "error_max_turns", "is_error": True}
    with pytest.raises(ClaudeCallError):
        parse_claude_envelope(json.dumps(env))


def test_api_key_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-nope")
    with pytest.raises(ApiKeyForbiddenError):
        assert_no_api_key()
