# Decisions

Choices made where the spec was ambiguous or silent. Each entry: **decision**, *why*, and **how to change it**.

## Scheduling and time

### 1. Local timezone defaults to `CET`, configurable via `BRIEFING_TZ`
- **Decision:** The guard uses the IANA zone `CET` (Central European Time, DST-aware: CET in winter, CEST in summer) unless the `BRIEFING_TZ` env var or repo variable is set.
- **Why:** A city-specific zone name in a public repo would reveal where the owner lives. `CET` follows the same EU DST rules as every Central European city, so behaviour is identical.
- **Change it:** Set the repo variable `BRIEFING_TZ` (e.g. `Europe/Lisbon`). If the UTC offset differs from Central European time, also adjust the two cron lines in `daily.yml`.

### 2. Hourly cron + a `wait` job instead of two fixed crons
- **Decision:** `daily.yml` runs every hour (`17 * * * *`). A first job (`python -m morning_signal wait`) sleeps until 07:45 local if that is at most 5.5 hours away, goes immediately if 07:45 has passed, and otherwise exits. The second job (guard, Claude Code, pipeline, archive) only runs when the first says `go`. It checks out the latest `main`, so a run queued behind another sees that run's archive commit.
- **Why:** GitHub's scheduled runs are best-effort. On this repo they arrived 11 to 13 hours late, and the original 05:45/06:45 UTC crons sent nothing in the morning. Firing hourly gives GitHub many chances to start a run during the night, and the wait turns any early start into an on-time send. Extra runs cost seconds of free runner time on a public repo; duplicates are prevented by the guard and the concurrency group.
- **Change it:** `SEND_AT` and `MAX_WAIT` in `src/morning_signal/guard.py` (keep `MAX_WAIT` below the wait job's `timeout-minutes: 345`), and the cron line in `daily.yml`.

## Collection

### 3. Anthropic, Meta AI and The Batch use community-maintained feeds
- **Decision:** Feeds come from `github.com/Olshansk/rss-feeds` (scraped XML). Anthropic Engineering is included alongside Anthropic News.
- **Why:** None of these sites publish an official RSS feed, and scraping HTML ourselves is brittle and out of scope.
- **Change it:** Edit the URLs in `sources.yaml`. A dead feed only logs a warning.

### 4. Hacker News uses one Algolia query plus a local keyword filter
- **Decision:** One `search_by_date` request (stories from the last 36h with ≥ 60 points, up to 300 hits), then a whole-word, case-insensitive keyword match on the title, keeping the top 10 by points.
- **Why:** One request instead of one per keyword. Filtering locally is deterministic and unit-testable.
- **Change it:** `keywords`, `min_points` and `limit` in `sources.yaml`.

### 5. Per-source limits plus a global cap of 40
- **Decision:** Each source has a `limit` (arXiv 2 per category, HN 10, most blogs 2–4). After dedupe, candidates are sorted newest first and capped at `max_candidates: 40`.
- **Why:** Stops a firehose source (arXiv, Simon Willison) from crowding out the others.
- **Change it:** `sources.yaml`.

### 6. Hugging Face Daily Papers are dated by `submittedOnDailyAt`
- **Decision:** Use the date the paper was featured on Daily Papers, not its arXiv `publishedAt`.
- **Why:** The arXiv date is usually several days old, so most papers would fail the 36-hour window.
- **Change it:** `collect/hf_papers.py`.

### 7. Feed entries without a date are dropped
- **Decision:** An entry is kept only if it has a published or updated date.
- **Why:** Without a date there's no way to tell whether it's fresh.
- **Change it:** `collect/feeds.py`, `parse_feed`.

## LLM stage

### 8. Claude Code runs locked down
- **Decision:** `claude -p --output-format json --json-schema <Briefing schema> --tools WebFetch --allowedTools WebFetch --disallowedTools "mcp__*" --permission-mode dontAsk --strict-mcp-config --setting-sources "" --no-session-persistence --max-turns 15`, in an empty temporary directory, with a 540-second timeout. Secrets Claude doesn't need (`PROFILE_MD`, `GMAIL_*`, `ANTHROPIC_API_KEY`) are stripped from its environment.
- **Why:** WebFetch is the only capability the task needs. This setup ignores project and user settings, `CLAUDE.md` files and MCP servers. 15 turns covers up to 5 fetches plus the structured-output turn. Flags were checked against `claude --help` for v2.1.x and the current docs. `--bare` is deliberately not used because it ignores OAuth.
- **Change it:** `claude_cli_runner` in `src/morning_signal/llm.py`.

### 9. Model: Claude Code's default, overridable
- **Decision:** No `--model` flag unless `MORNING_SIGNAL_MODEL` is set.
- **Why:** One call a day is cheap on any subscription tier, and the default model tracks the latest release.
- **Change it:** Set the repo variable `MORNING_SIGNAL_MODEL` (e.g. `sonnet`). `daily.yml` already passes it through.

### 10. Grounding check on top of schema validation
- **Decision:** A briefing whose `url` isn't one of the candidate URLs (after normalization) counts as invalid and triggers the retry.
- **Why:** It catches a hallucinated or mangled link before it reaches the inbox.
- **Change it:** `validate_briefing` in `llm.py`.

### 11. Summary length is validated at 150–320 words
- **Decision:** The prompt asks for 200–250 words. The validator accepts 150–320.
- **Why:** A 260-word summary shouldn't burn the only retry. Hard bounds still catch real failures, such as a one-liner or an essay.
- **Change it:** `SUMMARY_MIN_WORDS` and `SUMMARY_MAX_WORDS` in `models.py`.

### 12. Claude call failures also get the single retry
- **Decision:** A non-zero exit, timeout or unparsable output counts as a failed attempt, just like invalid JSON. There are still only 2 attempts in total.
- **Why:** Transient API hiccups shouldn't cost a day's email.
- **Change it:** `generate_briefing` in `llm.py`.

### 13. Retries resend the full original prompt
- **Decision:** The retry prompt is the original prompt plus the previous answer and the validation errors, in a fresh Claude session.
- **Why:** Sessions aren't persisted (`--no-session-persistence`), so each call has to be self-contained.
- **Change it:** `build_retry_prompt` in `llm.py`.

## Email and archive

### 14. `RECIPIENT_EMAIL` falls back to `GMAIL_USER`
- **Decision:** If the recipient is empty, the email goes to the sending account.
- **Why:** Sending to yourself is the common case.
- **Change it:** `load_smtp_settings` in `config.py`.

### 15. Dry-run writes three files and never archives
- **Decision:** `--dry-run` writes `out/email.html`, `out/email.txt` (with a subject line) and `out/briefing.json`. It never touches `archive/`.
- **Why:** You can iterate locally without blocking the next real run or committing anything. `out/` is gitignored.
- **Change it:** `pipeline.py`.

### 16. The archive commit rebases before pushing
- **Decision:** The commit step runs `git pull --rebase` before `git push`.
- **Why:** A push to `main` during the run would otherwise make the push fail.
- **Change it:** The "Commit archive" step in `daily.yml`.

## Privacy

### 17. The pre-commit hook uses `core.hooksPath`, not the pre-commit framework
- **Decision:** `.githooks/pre-commit` scans the staged contents of the files being committed. Enable it with `git config core.hooksPath .githooks`. CI runs the same script over all tracked files.
- **Why:** No extra dependency or config format.
- **Change it:** Wrap `scripts/check_no_pii.py` in a `.pre-commit-config.yaml` local hook if you prefer the framework.

### 18. PII rules: denylist terms match whole words, profile lines match verbatim
- **Decision:**
  - Denylist terms match case-insensitively as whole words, so a short term doesn't fire on unrelated words that contain it.
  - Profile lines of 4 or more characters must match verbatim.
  - Findings print only file, line and rule, never the matched text.
- **Why:** This keeps false positives low, and CI logs never echo the sensitive value they caught.
- **Change it:** `scripts/check_no_pii.py`.

### 19. The local git identity is a placeholder
- **Decision:** Local commits use `USERNAME <USERNAME@users.noreply.github.com>`.
- **Why:** A real name or email must never end up in public history.
- **Change it:** See `SETUP_CHECKLIST.md`, step 4.
