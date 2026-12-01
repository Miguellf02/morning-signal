"""CLI: `python -m morning_signal run [--dry-run] [--force]` and `guard`."""

from __future__ import annotations

import argparse
import os
import time
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv

from morning_signal import archive, config, guard
from morning_signal.pipeline import RunOptions, run


def _cmd_guard(force: bool) -> int:
    """Decide whether today's run should proceed; emit `proceed=` for GitHub Actions."""
    decision = guard.check(datetime.now(UTC), archive.read_entries(config.SENT_LOG), force=force)
    print(f"proceed={'true' if decision.proceed else 'false'}  # {decision.reason}")
    if not decision.proceed and (summary := os.environ.get("GITHUB_STEP_SUMMARY")):
        with Path(summary).open("a", encoding="utf-8") as fh:
            fh.write(f"## ☀️ morning-signal\n\n**Skipped:** {decision.reason}\n")
    if output := os.environ.get("GITHUB_OUTPUT"):
        with Path(output).open("a", encoding="utf-8") as fh:
            fh.write(f"proceed={'true' if decision.proceed else 'false'}\n")
    return 0


def _cmd_wait(force: bool) -> int:
    """Sleep until SEND_AT when it's close; emit `go=` for GitHub Actions."""
    plan = guard.WaitPlan(True, 0.0, "forced") if force else guard.wait_plan(datetime.now(UTC))
    print(f"go={'true' if plan.go else 'false'}  # {plan.reason}", flush=True)
    if plan.sleep_seconds > 0:
        time.sleep(plan.sleep_seconds)
    if output := os.environ.get("GITHUB_OUTPUT"):
        with Path(output).open("a", encoding="utf-8") as fh:
            fh.write(f"go={'true' if plan.go else 'false'}\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="morning_signal", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run_p = sub.add_parser("run", help="Run the full pipeline")
    run_p.add_argument("--dry-run", action="store_true", help="Write the email to out/")
    run_p.add_argument("--force", action="store_true", help="Bypass the time/already-sent guard")
    guard_p = sub.add_parser("guard", help="Only evaluate the run guard")
    guard_p.add_argument("--force", action="store_true")
    wait_p = sub.add_parser("wait", help="Wait for the send time if it's close")
    wait_p.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    # Local convenience: .env is gitignored. Never overrides real env (CI secrets).
    load_dotenv(config.REPO_ROOT / ".env", override=False)

    if args.command == "guard":
        return _cmd_guard(args.force)
    if args.command == "wait":
        return _cmd_wait(args.force)
    return run(RunOptions(dry_run=args.dry_run, force=args.force))


if __name__ == "__main__":
    raise SystemExit(main())
