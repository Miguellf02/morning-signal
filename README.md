# ☀️ morning-signal

**One AI story a day, picked for who you are and who you want to become, in your inbox before 08:00. Runs for €0.**

Most AI newsletters rank by what's loudest. morning-signal ranks by what's *useful to you*. Every morning it scouts ~17 sources, shortlists the best candidates, has Claude actually read them, and emails you the single item that best serves your trajectory. Each email comes with a plain-English explainer, one thing to try this week, and three professional English expressions taken from the article.

<img src="docs/email.png" alt="Example morning-signal email" width="420">

*An example email. The story is real and comes from [training-agent-mcp](https://github.com/Miguellf02/training-agent-mcp). Run `--dry-run` and open `out/email.html` to see your own.*

## How it works

```mermaid
flowchart LR
    A[⏰ GitHub Actions cron<br/>hourly] --> W[Wait<br/>until 07:45 local<br/>if within 5.5 h] --> B{Guard<br/>≥07:00 local?<br/>not sent today?}
    B -- no --> Z[exit 0]
    B -- yes --> C[collect<br/>Python, free<br/>HN · arXiv · HF · labs · blogs]
    C --> D[(candidates<br/>≤40, deduped)]
    D --> E[rank + write<br/>claude -p<br/>WebFetch only]
    E --> F{validate<br/>Pydantic V2}
    F -- invalid --> E
    F -- valid --> G[render<br/>HTML + text]
    G --> H[send<br/>Gmail SMTP]
    H --> I[archive<br/>public facts only<br/>git commit]
```

| Stage | What | Where |
|---|---|---|
| collect | Hacker News (Algolia), arXiv cs.AI/CL/LG, Hugging Face blog + Daily Papers, Anthropic, OpenAI, DeepMind, Meta AI, Simon Willison, Latent Space, Import AI, The Batch, AWS ML, Finextra AI. Last 36h, deduped by URL and against everything already sent. | [`collect/`](src/morning_signal/collect), [`sources.yaml`](sources.yaml) |
| rank + write | Claude Code headless gets your profile, the candidates and the last 7 headlines. It fetches the 3–5 most promising URLs, picks one and writes strict JSON. | [`prompts/rank_and_write.md`](prompts/rank_and_write.md), [`llm.py`](src/morning_signal/llm.py) |
| validate | Pydantic V2 `Briefing` schema, plus a check that the winner is actually one of the candidates. One retry with the errors fed back. | [`models.py`](src/morning_signal/models.py) |
| render + send | Mobile-friendly HTML (inline CSS, no images) + plain-text fallback, over Gmail SMTP/SSL. | [`render.py`](src/morning_signal/render.py), [`send.py`](src/morning_signal/send.py) |
| archive | Appends `{date, headline, url, source}` to [`archive/sent.jsonl`](archive) and commits. | [`archive.py`](src/morning_signal/archive.py) |

## Why subscription auth instead of the API

- **€0 marginal cost.** GitHub Actions is free on public repos, and Claude Code runs on the Claude subscription you already pay for. One call a day is a rounding error on a Pro/Max plan's usage limits.
- **`claude setup-token`** runs a browser login once and prints a long-lived (1 year) OAuth token. Store it as the `CLAUDE_CODE_OAUTH_TOKEN` secret and headless `claude -p` authenticates with it in CI.
- **The precedence gotcha.** If `ANTHROPIC_API_KEY` is present, Claude Code uses it *instead of* the OAuth token, silently and with no prompt in `-p` mode, and you're billed per token on the API. So this project refuses that key at three layers:
  1. The workflow fails fast if `ANTHROPIC_API_KEY` is set in the environment or exists as a repo secret.
  2. The Python pipeline refuses to start if it sees the variable.
  3. The `claude` subprocess gets an environment with the variable stripped.
- Don't use `claude --bare` here: bare mode ignores OAuth and only reads `ANTHROPIC_API_KEY`.

## Setup (5 steps, about 5 minutes)

1. **Fork** this repo (keep it public so Actions minutes are free).
2. **Get a Claude token:** run `claude setup-token` locally (requires a Claude Pro/Max/Team plan) and copy the token.
3. **Create a Gmail App Password:** turn on 2-Step Verification, then generate one at <https://myaccount.google.com/apppasswords>.
4. **Add 5 repo secrets** (*Settings → Secrets and variables → Actions*, or `gh secret set`):

   | Secret | Value |
   |---|---|
   | `CLAUDE_CODE_OAUTH_TOKEN` | output of `claude setup-token` |
   | `GMAIL_USER` | the Gmail address that sends |
   | `GMAIL_APP_PASSWORD` | the 16-character App Password |
   | `RECIPIENT_EMAIL` | where the briefing goes |
   | `PROFILE_MD` | your profile in Markdown; start from [`profile.example.md`](profile.example.md) |

5. **Run it:** *Actions → daily briefing → Run workflow* with `force: true`, then check your inbox. After that it runs on its own every morning.

Optional repo **variables**: `BRIEFING_TZ` (IANA zone, default `CET`) and `MORNING_SIGNAL_MODEL` (e.g. `sonnet`; default is Claude Code's default). Using a zone other than Central European time? Also adjust the two cron lines (see below).

### Local development

```bash
uv sync
cp profile.example.md profile.local.md   # edit it; gitignored
echo 'RECIPIENT_EMAIL=you@example.com' > .env
git config core.hooksPath .githooks      # PII pre-commit hook

uv run python -m morning_signal run --dry-run --force   # writes out/email.html
uv run ruff check . && uv run mypy && uv run pytest
```

`--dry-run` runs the real pipeline (live sources and a real `claude -p` call using your local login) but writes `out/email.html`, `out/email.txt` and `out/briefing.json` instead of sending, and doesn't touch the archive.

## Design decisions

**Deterministic collection, LLM only for judgment.** Fetching RSS and APIs is plain Python: free, fast, testable with fixtures, and it can't hallucinate a URL. The model is used only where it adds value: reading a shortlist and judging relevance against a profile. Each source fails independently; the run only fails if *every* source does.

**Schema validation + one retry.** The model's output is parsed into a strict Pydantic V2 model: headline ≤ 90 chars, summary word count, exactly three phrases, at most two runners-up, no extra fields. There's also a grounding check: the chosen URL must be one of the candidates. On failure the validation errors go back to the model once. If it fails again the job exits non-zero, and GitHub emails you the failed run. You get no email rather than a broken one.

**Locked-down headless Claude.** `claude -p --tools WebFetch --allowedTools WebFetch --permission-mode dontAsk --strict-mcp-config --setting-sources "" --max-turns 15 --json-schema …`, run in an empty temporary directory. It can read web pages, and that's all. Candidate text and fetched pages are marked as untrusted data in the prompt.

**Archive-based dedupe.** `archive/sent.jsonl` is the only state. It drives URL dedupe (normalized: scheme, `www.`, trailing slash and `utm_*` are ignored), the "already sent today" guard, and the "last 7 headlines" anti-repeat context. No database.

**Late cron, exact send time.** GitHub's cron is UTC-only and best-effort: on a new repo, scheduled runs arrived up to 13 hours late. So the workflow fires every hour, and a first `wait` job decides: if 07:45 local is less than 5.5 hours away it sleeps until then; if it has passed it goes now; otherwise it exits in seconds. The guard then lets exactly one run send (local time ≥ 07:00 and nothing archived for today's local date), the concurrency group queues the rest, and each run checks out the latest `main` so a queued run sees the archive commit of the one before it. The wait is computed in UTC, so it stays correct across the CET/CEST switch.

**The 60-day inactivity gotcha.** GitHub disables scheduled workflows on public repos with no activity for 60 days. The daily archive commit keeps the repo active indefinitely.

**Profile-as-secret privacy design.** The repo is public, but the person it's for isn't:
- The profile lives only in the `PROFILE_MD` secret (or a gitignored `profile.local.md`) and is injected into the public prompt template at runtime via `{{PROFILE}}`.
- It is never logged, printed, archived or written to the step summary.
- Everything personalized (`why_you`, `takeaway`, `english_corner`) exists only in the email. The archive stores public facts only: date, headline, URL, source.
- [`scripts/check_no_pii.py`](scripts/check_no_pii.py) runs as a pre-commit hook and in CI. It blocks any `@gmail.com` address, any term from a local, untracked denylist, and any line of your local profile.

## Project layout

```
src/morning_signal/
  collect/        hn.py · feeds.py · hf_papers.py   # free, deterministic
  models.py       Candidate · Briefing · ArchiveEntry
  llm.py          prompt build · claude -p · validate + retry
  guard.py        DST-aware run guard
  render.py       Jinja2 → HTML + text
  send.py         Gmail SMTP/SSL
  pipeline.py     orchestration, timings, step summary
prompts/rank_and_write.md
sources.yaml
archive/          sent.jsonl + YYYY/MM-DD.md (public facts only)
scripts/check_no_pii.py
.github/workflows/  daily.yml · ci.yml
```

## License

MIT
