from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_no_pii", ROOT / "scripts/check_no_pii.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_no_pii"] = module
    spec.loader.exec_module(module)
    return module


pii = _load()


def _scan(tmp: Path, files: dict[str, str], deny: str = "", profile: str = "") -> list[str]:
    for name, text in files.items():
        (tmp / name).write_text(text)
    (tmp / "deny.txt").write_text(deny)
    (tmp / "profile.md").write_text(profile)
    found = pii.scan_paths(tmp, list(files), tmp / "deny.txt", tmp / "profile.md")
    return [f"{f.path}:{f.line}:{f.rule}" for f in found]


def test_clean_file_passes(tmp_path: Path) -> None:
    assert _scan(tmp_path, {"a.md": "Contact you@example.com\n"}) == []


def test_gmail_address_flagged(tmp_path: Path) -> None:
    address = "someone.x@" + "GMAIL.com"  # split so this file doesn't trip the checker
    assert _scan(tmp_path, {"a.md": f"ok\nmail {address}\n"}) == ["a.md:2:gmail-address"]


def test_denylist_case_insensitive_whole_word(tmp_path: Path) -> None:
    files = {"a.py": "# by ACME corp\n", "b.py": "acmeish is fine\n"}
    assert _scan(tmp_path, files, deny="Acme\n") == ["a.py:1:denylist"]


def test_profile_line_flagged(tmp_path: Path) -> None:
    profile = "# Secret heading\n\n- Works on secret project Zeta\n"
    files = {"a.md": "intro\n- Works on secret project Zeta\n"}
    assert _scan(tmp_path, files, profile=profile) == ["a.md:2:profile-line"]


def test_missing_optional_files_only_runs_gmail_check(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("Acme\n")
    found = pii.scan_paths(tmp_path, ["a.md"], tmp_path / "nope.txt", tmp_path / "nope.md")
    assert found == []


def test_findings_do_not_echo_sensitive_text(tmp_path: Path) -> None:
    out = _scan(tmp_path, {"a.md": "Acme\n"}, deny="Acme\n")
    assert all("Acme" not in line for line in out)
