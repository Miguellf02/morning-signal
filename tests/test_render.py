from __future__ import annotations

from datetime import date

from markupsafe import escape

from morning_signal.models import Briefing
from morning_signal.render import render
from tests.conftest import valid_briefing_dict

DAY = date(2026, 3, 10)


def _briefing(**overrides: object) -> Briefing:
    data = valid_briefing_dict()
    data.update(overrides)
    return Briefing.model_validate(data)


def test_subject_has_sun_and_headline() -> None:
    email = render(_briefing(), DAY, 12)
    assert email.subject == "☀️ Why MCP servers need evals before they need features"


def test_html_is_mobile_friendly_inline_css_no_images() -> None:
    html = render(_briefing(), DAY, 12).html
    assert 'name="viewport"' in html
    assert "max-width:600px" in html
    assert "<img" not in html
    assert "<style" not in html  # inline CSS only
    assert "Tuesday, 10 March 2026" in html


def test_html_contains_all_sections() -> None:
    b = _briefing()
    html = render(b, DAY, 12).html
    for text in (b.why_you, b.takeaway, "Also worth a look", "English corner", "table stakes"):
        assert escape(text) in html
    assert "https://example.com/evals" in html


def test_html_escapes_model_output() -> None:
    html = render(_briefing(headline="<script>alert(1)</script>"), DAY, 1).html
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_text_fallback() -> None:
    text = render(_briefing(), DAY, 12).text
    assert "WHY THIS MATTERS TO YOU" in text
    assert "ENGLISH CORNER" in text
    assert "- table stakes: the minimum" in text
    assert "<" not in text


def test_summary_paragraphs_split() -> None:
    summary = " ".join(["alpha"] * 110) + "\n\n" + " ".join(["beta"] * 110)
    html = render(_briefing(summary=summary), DAY, 1).html
    assert html.count("font-size:17px") == 2


def test_no_runners_up_section_when_empty() -> None:
    html = render(_briefing(also_worth_a_look=[]), DAY, 1).html
    assert "Also worth a look" not in html
