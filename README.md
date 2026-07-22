# AI Visibility Tracker — Country Road Group

Tracks how often and how favorably CRG's brands (Country Road, Witchery,
Trenery, Mimco, Politix) show up when people ask AI assistants for shopping
recommendations, versus a competitor set. Runs a curated panel of prompts
against ChatGPT, Gemini, Claude, and Perplexity, then analyzes the responses
for brand mentions, ranking, sentiment, and website citations. Results are
stored locally in SQLite and viewed in a Streamlit dashboard.

No provider exposes real user↔AI conversation logs to third parties, so this
is the standard industry workaround ("AI visibility"/GEO tracking, as used by
tools like Profound and Otterly): a simulated prompt panel, not real user
traffic.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e . -r requirements.txt
cp .env.example .env
```

Edit `.env` and add whichever API keys you have (see below) — **you don't
need all four**. A provider with no key set is automatically skipped at run
time; add the rest later and future runs pick them up with no code changes.

## API keys

| Platform | Sign up | Key format | Funding |
|---|---|---|---|
| Anthropic (Claude) | console.anthropic.com → API Keys | `sk-ant-...` | funded account required |
| Gemini | aistudio.google.com → Get API Key | — | free tier available |
| OpenAI (ChatGPT) | platform.openai.com → API keys | `sk-...` | funded account required |
| Perplexity | perplexity.ai/settings/api | `pplx-...` | funded account required |

**Model names change often** — this repo intentionally does not hardcode a
default for `OPENAI_MODEL` or `GEMINI_MODEL`; you must set them in `.env`.
Check each provider's current model list before your first run:
- OpenAI: https://platform.openai.com/docs/models
- Gemini: https://ai.google.dev/gemini-api/docs/models

`ANTHROPIC_MODEL` (`claude-sonnet-5`), `ANTHROPIC_SENTIMENT_MODEL`
(`claude-haiku-4-5-20251001`), and `PERPLEXITY_MODEL` (`sonar`) have stable
defaults and don't need to be set unless you want to override them.

Recommend setting spend caps/alerts in each provider's billing console
before scaling up the prompt panel.

## Running

```bash
# See which providers are active and how much config was loaded, without calling any APIs:
python -m aivisibility.cli run --dry-run

# Run the full prompt panel against every provider with a key set:
python -m aivisibility.cli run --label "first run"

# View results:
streamlit run dashboard/app.py
```

Each run only queries providers with an API key present in `.env` — the
dashboard shows how many of the 4 platforms were actually queried for the
run you're viewing (e.g. "2/4 platforms").

## Editing the panel

- `config/brands.yaml` — CRG's owned brands. Domains should be re-confirmed
  against the live storefronts before your first real run.
- `config/competitors.yaml` — the competitor set for share-of-voice. Fully
  editable — add/remove brands as needed.
- `config/prompts.yaml` — the prompt panel, categorized. Start small (the
  shipped set has ~10 prompts) and scale to 30–50 once the pipeline feels
  right. `prompt_key` is a stable join key across runs — edit `text` freely,
  but changing `prompt_key` starts a new trend line for that prompt.

## Cost guidance

Rough cost per full run across all 4 platforms (illustrative — re-check
current pricing before scaling):

| Platform | Approx. cost / 40-prompt run |
|---|---|
| Anthropic (Sonnet 5) | $0.20–0.30 |
| OpenAI (current cheap tier) | $0.01–0.05 |
| Gemini (flash tier) | $0.01–0.05 (free tier: $0) |
| Perplexity (`sonar`, mostly driven by a ~$5/1,000-request search fee) | $0.15–0.35 |
| **Total (all 4)** | **~$0.40–0.70** |

**With only Anthropic funded and Gemini on its free tier** (a common
starting point), a run costs roughly **$0.20–0.30** for 2 of 4 platforms.
Fund OpenAI/Perplexity whenever ready — no code changes needed, just add
the keys.

Gemini's free tier has tighter rate limits than paid tiers; the built-in
retry/backoff (via `tenacity`) handles transient 429s, but a large panel may
run slower on the free tier.

## Architecture

```
config/            brands, competitors, prompts (YAML, user-editable)
src/aivisibility/
  config_loader.py   loads + validates config, determines active providers
  storage/           SQLite schema (db.py) + typed query helpers (repository.py)
  providers/          one module per AI platform, common Provider interface
  analysis/           mention detection, citation matching, sentiment
  runner.py           orchestrates one full run
  cli.py              `python -m aivisibility.cli run`
dashboard/app.py     Streamlit dashboard (query logic stays in repository.py)
tests/                unit tests; provider tests mock the HTTP/SDK layer, no live calls
```

No ORM, no task queue, no server DB — this is a single-purpose personal
tool, so plain SQLite + a thin repository layer keeps things simple while
still separating config/storage/providers/analysis/dashboard cleanly.

## Data model notes

- `mentions` has one row per `(response, brand)` pair, including
  non-mentions — this makes share-of-voice a plain `GROUP BY` rather than
  `LEFT JOIN`/`COALESCE` gymnastics.
- "Country Road" is also a common English phrase, so every match for it is
  flagged `needs_review=1` regardless of heuristic confidence — check the
  dashboard's Raw drill-down tab, "Needs review only" filter, before
  trusting Country Road mention counts.
- Perplexity is the only provider that returns real web citations; other
  platforms' "citation" signal is a fallback regex scan for inline
  domain-looking text, noted in the dashboard's Citations tab.

## Adding a scheduler later

Runs are on-demand today (`python -m aivisibility.cli run`). To automate
them, add a Windows Task Scheduler entry that runs that same command on a
schedule — the architecture doesn't need to change for this.

## Tests

```bash
pytest
```

All tests run offline against mocked provider responses and a temporary
SQLite database — no API keys or network access required.
