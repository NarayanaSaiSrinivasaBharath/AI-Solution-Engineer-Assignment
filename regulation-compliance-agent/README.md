# Regulation Compliance Agent (proof of concept)

> Work in progress: checkpoint 3 of 5. Full README comes in checkpoint 5.

Extracts testable rules from a public FCA source (BCOBS 2, payment-service communications)
with an LLM, then checks marketing copy against each rule and shows the reasoning per finding.

Hypothetical interview exercise. Synthetic marketing text, public sources only, not legal advice.

## Status

| Checkpoint | Scope | State |
|---|---|---|
| 0 | Data models, LLM seam, fixtures, tests | Done |
| 1 | Source file, extraction prompt, quote verification, Anthropic adapter | Done |
| 2 | Evaluation prompt, coverage and evidence checks | Done (offline tests only) |
| 3 | Streamlit UI (multi-page: Rules, Check, Results, How it works) | Done |
| 4 | Real end-to-end LLM run | Anthropic provider live-verified |
| 5 | Documentation, prompts, AI-use note | |

The default local configuration uses the Anthropic provider. Fixture mode remains available for offline tests and demos by setting `LLM_PROVIDER=fake`; fixture output is always labelled as fixture output in the UI.

Source: BCOBS 2.2 (FCA Handbook), see `data/SOURCE.md`. It covers 'fair, clear and not misleading' and the 'guaranteed' wording guidance, but not urgency or risk-warning rules.

## Run the app

```bash
streamlit run app.py
```

The app invokes Anthropic for rule extraction and copy evaluation when
`LLM_PROVIDER=anthropic`. Copy `.env.example` to `.env`, replace
`ANTHROPIC_API_KEY=your-anthropic-api-key` with a valid key, and configure
`ANTHROPIC_MODEL` if needed. Keep `.env` local; it is ignored by Git.

On the **Rules** page, click **Extract rules** to make the live extraction call.
On **Check copy**, click **Run check** to make the live evaluation call.
If no API key is configured or an invalid key is used, the app reports the
configuration/API error rather than silently switching to fixtures.

## Run the tests

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m pytest -q
```

To run the app with Anthropic:

```bash
cp .env.example .env
# Edit .env and set ANTHROPIC_API_KEY to a valid key.
streamlit run app.py
```

See `DECISIONS.md` for the reasoning behind each design choice.
