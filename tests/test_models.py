from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from morning_signal.models import Briefing
from tests.conftest import valid_briefing_dict


def test_valid_briefing_parses() -> None:
    b = Briefing.model_validate(valid_briefing_dict())
    assert str(b.url) == "https://example.com/mcp-agents"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("headline", "x" * 91),
        ("url", "not a url"),
        ("summary", "too short"),
        ("english_corner", []),
        ("also_worth_a_look", [{"title": "a", "url": "https://a.com", "one_liner": "b"}] * 3),
        ("why_you", ""),
    ],
)
def test_invalid_fields_rejected(field: str, value: Any) -> None:
    data = valid_briefing_dict()
    data[field] = value
    with pytest.raises(ValidationError):
        Briefing.model_validate(data)


def test_extra_fields_forbidden() -> None:
    data = valid_briefing_dict()
    data["surprise"] = "nope"
    with pytest.raises(ValidationError):
        Briefing.model_validate(data)


def test_english_corner_must_be_exactly_three() -> None:
    data = valid_briefing_dict()
    corner = data["english_corner"]
    assert isinstance(corner, list)
    data["english_corner"] = [*corner, corner[0]]
    with pytest.raises(ValidationError):
        Briefing.model_validate(data)
