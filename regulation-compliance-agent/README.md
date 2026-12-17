# Regulation Compliance Agent (proof of concept)

> Work in progress: checkpoint 3 of 5. Full README comes in checkpoint 5.

Extracts testable rules from a public FCA source (BCOBS 2, payment-service communications)
with an LLM, then checks marketing copy against each rule and shows the reasoning per finding.

Hypothetical interview exercise. Synthetic marketing text, public sources only, not legal advice.

## Status

| Checkpoint | Scope | State |
|---|---|---|
| 0 | Data models, LLM seam, fixtures, tests | Done |
| 1 | Source file, extraction prompt, quote verification, Anthropic adapter | Done (adapter untested live) |
| 2 | Evaluation prompt, coverage and evidence checks | Done (offline tests only) |
| 3 | Streamlit UI (multi-page: Rules, Check, Results, How it works) | Done, checked in a browser in fixture mode |
| 4 | Real end-to-end LLM run | Next, needs an API key |
| 5 | Documentation, prompts, AI-use note | |

**No real LLM call has been made yet.** The Anthropic adapter is covered by offline stub tests only; everything else runs on labelled fixtures.

Source: BCOBS 2.2 (FCA Handbook), see `data/SOURCE.md`. It covers 'fair, clear and not misleading' and the 'guaranteed' wording guidance, but not urgency or risk-warning rules.

## Run the app

```bash
streamlit run app.py
```

Without a key it starts in a clearly labelled fixture mode. For a real run set
`LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` in `.env`.

## Run the tests

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m pytest -q
```

See `DECISIONS.md` for the reasoning behind each design choice.
