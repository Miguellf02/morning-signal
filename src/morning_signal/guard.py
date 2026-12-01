"""Run guard: hourly UTC crons + a wait step + this check = one email at 07:45 local, all year.

GitHub's cron can fire hours late, so the workflow runs hourly. A run that starts in the
hours before SEND_AT waits for it (wait_plan); the guard then lets exactly one run send.

The local zone defaults to Central European Time (IANA "CET", which observes CEST in
summer). Override with the BRIEFING_TZ env var, e.g. BRIEFING_TZ=Europe/Lisbon.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from morning_signal.archive import already_sent_on
from morning_signal.models import ArchiveEntry

DEFAULT_TZ = "CET"
EARLIEST_LOCAL = time(7, 0)
SEND_AT = time(7, 45)
# Must stay below the wait job's timeout (345 min) and GitHub's 6 h job limit.
MAX_WAIT = timedelta(hours=5, minutes=30)


def local_tz() -> ZoneInfo:
    return ZoneInfo(os.environ.get("BRIEFING_TZ") or DEFAULT_TZ)


@dataclass(frozen=True)
class GuardDecision:
    proceed: bool
    reason: str
    local_date: date


def local_today(now_utc: datetime, tz: ZoneInfo | None = None) -> date:
    return now_utc.astimezone(tz or local_tz()).date()


def check(
    now_utc: datetime,
    entries: list[ArchiveEntry],
    *,
    force: bool = False,
    tz: ZoneInfo | None = None,
) -> GuardDecision:
    if now_utc.tzinfo is None:
        raise ValueError("now_utc must be timezone-aware")
    local = now_utc.astimezone(tz or local_tz())
    today = local.date()
    if force:
        return GuardDecision(True, "forced", today)
    if local.time() < EARLIEST_LOCAL:
        return GuardDecision(False, f"too early ({local:%H:%M} local)", today)
    if already_sent_on(entries, today):
        return GuardDecision(False, f"already sent for {today.isoformat()}", today)
    return GuardDecision(True, f"ok ({local:%H:%M} local)", today)


@dataclass(frozen=True)
class WaitPlan:
    go: bool
    sleep_seconds: float
    reason: str


def wait_plan(now_utc: datetime, *, tz: ZoneInfo | None = None) -> WaitPlan:
    """Decide whether this run should wait for SEND_AT, go now, or exit (too early to wait)."""
    if now_utc.tzinfo is None:
        raise ValueError("now_utc must be timezone-aware")
    zone = tz or local_tz()
    local = now_utc.astimezone(zone)
    target = datetime.combine(local.date(), SEND_AT, tzinfo=zone)
    # Subtract in UTC: same-tzinfo subtraction ignores a DST change in between.
    gap = target.astimezone(UTC) - now_utc.astimezone(UTC)
    if gap <= timedelta(0):
        return WaitPlan(True, 0.0, f"past {SEND_AT:%H:%M} local, go now")
    if gap <= MAX_WAIT:
        return WaitPlan(True, gap.total_seconds(), f"waiting {gap} until {SEND_AT:%H:%M} local")
    return WaitPlan(False, 0.0, f"too early to wait ({local:%H:%M} local)")
