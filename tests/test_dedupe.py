from __future__ import annotations

from morning_signal.dedupe import dedupe, normalize_url
from morning_signal.models import Candidate
from tests.conftest import NOW


def _c(url: str, source: str = "S") -> Candidate:
    return Candidate(title="t", url=url, source=source, published_at=NOW)


def test_normalize_strips_tracking_www_slash_fragment_scheme() -> None:
    assert normalize_url("http://www.Example.com/a/?utm_source=x&b=2#frag") == normalize_url(
        "https://example.com/a?b=2"
    )


def test_normalize_keeps_meaningful_query() -> None:
    assert normalize_url("https://x.com/item?id=1") != normalize_url("https://x.com/item?id=2")


def test_dedupe_within_batch_first_wins() -> None:
    out = dedupe([_c("https://a.com/x", "first"), _c("https://a.com/x/", "second")], set())
    assert [c.source for c in out] == ["first"]


def test_dedupe_against_already_sent() -> None:
    out = dedupe([_c("https://a.com/x"), _c("https://b.com/y")], {"http://www.a.com/x"})
    assert [c.url for c in out] == ["https://b.com/y"]
