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


# --- wait_plan: hourly crons + wait step ---------------------------------------

from datetime import timedelta  # noqa: E402

from morning_signal.guard import MAX_WAIT, wait_plan  # noqa: E402


def test_wait_in_window_sleeps_until_send_time_winter() -> None:
    plan = wait_plan(_utc(WINTER_DAY, 3, 45))  # 04:45 local, 3 h before 07:45
    assert plan.go
    assert plan.sleep_seconds == timedelta(hours=3).total_seconds()


def test_wait_in_window_summer() -> None:
    plan = wait_plan(_utc(SUMMER_DAY, 4, 15))  # 06:15 local
    assert plan.go
    assert plan.sleep_seconds == timedelta(hours=1, minutes=30).total_seconds()


def test_after_send_time_goes_now() -> None:
    plan = wait_plan(_utc(WINTER_DAY, 9, 0))  # 10:00 local
    assert plan.go and plan.sleep_seconds == 0


def test_too_early_to_wait_exits() -> None:
    plan = wait_plan(_utc(WINTER_DAY, 0, 30))  # 01:30 local, 6h15 before
    assert not plan.go


def test_evening_goes_now_and_guard_decides() -> None:
    # 22:00 local is "past 07:45" for today: it goes now, and the guard decides if
    # today's email is still missing.
    plan = wait_plan(_utc(WINTER_DAY, 21, 0))
    assert plan.go and plan.sleep_seconds == 0


def test_wait_never_exceeds_max() -> None:
    for minute in range(0, 24 * 60, 7):
        plan = wait_plan(_utc(WINTER_DAY, 0, 0) + timedelta(minutes=minute))
        assert plan.sleep_seconds <= MAX_WAIT.total_seconds()


def test_wait_correct_across_spring_dst_change() -> None:
    # 29 March 2026: clocks jump 02:00 -> 03:00 local. 00:30 UTC is 01:30 CET;
    # 07:45 CEST is 05:45 UTC, so the real gap is 5h15m, not 6h15m.
    plan = wait_plan(datetime(2026, 3, 29, 0, 30, tzinfo=UTC))
    assert plan.go
    assert plan.sleep_seconds == timedelta(hours=5, minutes=15).total_seconds()
