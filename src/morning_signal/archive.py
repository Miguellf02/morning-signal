"""Public archive of sent briefings: date, headline, url, source. Nothing else."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from morning_signal.models import ArchiveEntry, Briefing


def read_entries(sent_log: Path) -> list[ArchiveEntry]:
    if not sent_log.exists():
        return []
    return [
        ArchiveEntry.model_validate_json(line)
        for line in sent_log.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def sent_urls(entries: list[ArchiveEntry]) -> set[str]:
    return {e.url for e in entries}


def recent_headlines(entries: list[ArchiveEntry], n: int = 7) -> list[str]:
    return [e.headline for e in sorted(entries, key=lambda e: e.date)[-n:]]


def already_sent_on(entries: list[ArchiveEntry], day: date) -> bool:
    return any(e.date == day for e in entries)


def to_entry(briefing: Briefing, day: date) -> ArchiveEntry:
    # Deliberately copies only public facts; personalized fields never leave the email.
    return ArchiveEntry(
        date=day, headline=briefing.headline, url=str(briefing.url), source=briefing.source
    )


def append(entry: ArchiveEntry, archive_dir: Path) -> Path:
    archive_dir.mkdir(parents=True, exist_ok=True)
    with (archive_dir / "sent.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(entry.model_dump_json() + "\n")
    md_path = archive_dir / f"{entry.date:%Y}" / f"{entry.date:%m-%d}.md"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(
        f"# {entry.date.isoformat()}\n\n"
        f"**[{entry.headline}]({entry.url})**\n\n"
        f"Source: {entry.source}\n",
        encoding="utf-8",
    )
    return md_path
