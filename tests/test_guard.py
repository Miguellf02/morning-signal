from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from morning_signal.guard import check
from morning_signal.models import ArchiveEntry

WINTER_DAY = date(2026, 1, 15)  # CET, UTC+1
SUMMER_DAY = date(2026, 7, 15)  # CEST, UTC+2


def _utc(d: date, h: int, m: int) -> datetime:
    return datetime(d.year, d.month, d.day, h, m, tzinfo=UTC)


def _entry(d: date) -> ArchiveEntry:
    return ArchiveEntry(date=d, headline="h", url="https://x", source="s")


def test_winter_early_cron_is_too_early() -> None:
    decision = check(_utc(WINTER_DAY, 5, 45), [])  # 06:45 local
    assert not decision.proceed
    assert "too early" in decision.reason


def test_winter_late_cron_runs() -> None:
    decision = check(_utc(WINTER_DAY, 6, 45), [])  # 07:45 local
    assert decision.proceed
    assert decision.local_date == WINTER_DAY


def test_summer_early_cron_runs() -> None:
    assert check(_utc(SUMMER_DAY, 5, 45), []).proceed  # 07:45 local


def test_summer_late_cron_skips_when_already_sent() -> None:
    decision = check(_utc(SUMMER_DAY, 6, 45), [_entry(SUMMER_DAY)])  # 08:45 local
    assert not decision.proceed
    assert "already sent" in decision.reason


def test_yesterdays_entry_does_not_block_today() -> None:
    assert check(_utc(SUMMER_DAY, 5, 45), [_entry(date(2026, 7, 14))]).proceed


def test_local_date_used_not_utc_date() -> None:
    # 23:30 UTC on Jul 14 is 01:30 on Jul 15 local: too early, local date is the 15th.
    decision = check(datetime(2026, 7, 14, 23, 30, tzinfo=UTC), [])
    assert decision.local_date == SUMMER_DAY
    assert not decision.proceed


def test_force_bypasses_everything() -> None:
    assert check(_utc(WINTER_DAY, 3, 0), [_entry(WINTER_DAY)], force=True).proceed


def test_naive_datetime_rejected() -> None:
    with pytest.raises(ValueError):
        check(datetime(2026, 1, 1, 8, 0), [])


def test_timezone_override(monkeypatch: pytest.MonkeyPatch) -> None:
    # 06:45 UTC in January is 06:45 in Lisbon (UTC+0): too early there.
    monkeypatch.setenv("BRIEFING_TZ", "Europe/Lisbon")
    assert not check(_utc(WINTER_DAY, 6, 45), []).proceed
