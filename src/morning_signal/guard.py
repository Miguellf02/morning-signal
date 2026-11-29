"""Run guard: two UTC crons + this check = exactly one email at ~07:45 local time, all year.

The local zone defaults to Central European Time (IANA "CET", which observes CEST in
summer). Override with the BRIEFING_TZ env var, e.g. BRIEFING_TZ=Europe/Lisbon.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from morning_signal.archive import already_sent_on
from morning_signal.models import ArchiveEntry

DEFAULT_TZ = "CET"
EARLIEST_LOCAL = time(7, 0)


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
