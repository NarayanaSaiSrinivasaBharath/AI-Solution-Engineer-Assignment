# Regulation Compliance Agent
A proof-of-concept **Regulation Compliance Agent** for the AI Solution Engineer assignment. It extracts individually testable rules from a public FCA source, applies those rules to marketing copy, and presents each finding with its reasoning and supporting evidence.
The app is in [`regulation-compliance-agent/`](regulation-compliance-agent/). Run it from that directory:
```bash
cd regulation-compliance-agent
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Add your Anthropic API key to .env
streamlit run app.py
```
For a keyless demo, set `LLM_PROVIDER=fake` in `.env`. Fixture output is clearly labelled in the UI and must not be treated as model-generated output.
## What it does
- Ingests **BCOBS 2.2, The fair, clear and not misleading rule**, from the public FCA Handbook.
- Uses Anthropic structured tool use to extract atomic rules from the source.
- Displays each rule with provision type, requirement, test question, applicability, source quote and quote verification.
- Evaluates marketing copy against every applicable rule and shows the status, reasoning, evidence and missing information for each finding.
- Verifies source and marketing-copy quotes by code rather than trusting the model.
- Reports incomplete output: missing, unknown or duplicate rule IDs become visible coverage issues, and a missing finding becomes `evaluation_failed`.
- Provides a report-level scope assessment to identify when the selected source may not cover the advertised product or service.
Example copy can be entered on the **Check copy** page. The included fixtures demonstrate a misleading/guarantee-style financial advertisement and verify the full pipeline without an API key.
## Regulatory source and scope
The source is [`bcobs_2_2.txt`](regulation-compliance-agent/data/bcobs_2_2.txt), copied from the public FCA Handbook. Source provenance is documented in [`data/SOURCE.md`](regulation-compliance-agent/data/SOURCE.md).
BCOBS 2.2 covers fair, clear and not misleading communications and guidance on terms such as "guaranteed", "protected" and "secure". It is intentionally narrower than the full Consumer Duty or every FCA marketing rule. It does **not** provide a complete rule set for urgency, scarcity, risk warnings or all financial promotions.
This is a hypothetical interview exercise using public and synthetic text. It is not legal advice and a "no concern identified" status is not a compliance clearance.
## Pipeline
```text
Source text
  -> extraction prompt
  -> Anthropic structured output
  -> Pydantic schema validation
  -> code assigns rule IDs
  -> source-quote verification
  -> visible rule set
Rule set + marketing copy
  -> evaluation prompt
  -> Anthropic structured output
  -> Pydantic schema validation
  -> rule coverage check
  -> marketing-evidence verification
  -> findings and scope assessment
```
The stages are implemented separately in `regcheck/extract.py` and `regcheck/evaluate.py`. Data contracts, provider access and validation are separated so the UI and model output do not control deterministic IDs or result status.
## Key decisions
- **Python + Streamlit:** The smallest maintainable UI for a proof of concept in a few hours. It keeps the interface, data contracts and pipeline easy to inspect in one language.
- **Raw provider SDK, not LangGraph or LangChain:** There are two straightforward LLM calls, no branching workflow, persistence or resumable human-approval process in the POC. A thin `generate()` seam in `regcheck/llm.py` is sufficient and easier to debug.
- **Anthropic structured tool use:** The adapter requests a named tool and validates the response with Pydantic. Anthropic is the default provider; the repository is provider-keyed rather than claiming vendor independence.
- **Pydantic plus strict schemas:** Required fields and allowed statuses are enforced. Separate LLM-facing and code-side models ensure that only code can assign rule IDs or set `evaluation_failed`.
- **Code-side verification:** Source quotes and marketing evidence are normalised and checked against their original text. Missing, duplicate or unknown rule IDs are reported rather than inferred.
- **Extract once, evaluate many:** Rules are cached in the session only for the current source, prompt, model and schema combination. Re-extraction is required after one of those inputs changes.
- **Human oversight:** The app does not make a final legal determination. It shows the source evidence and uncertainty needed for a reviewer to assess the result.
The detailed trade-offs are recorded in [`DECISIONS.md`](regulation-compliance-agent/DECISIONS.md).
## Prompts
The exact prompts are versioned in [`prompts/`](regulation-compliance-agent/prompts/):
- [`prompts/extraction_v1.md`](regulation-compliance-agent/prompts/extraction_v1.md) — asks for atomic obligations, verbatim source quotes and explicit applicability.
- [`prompts/evaluation_v1.md`](regulation-compliance-agent/prompts/evaluation_v1.md) — asks for one finding per rule, verbatim copy evidence and a report-level scope assessment.
HTML design comments are stripped before sending. The prompt version is included in the rule-set cache key. The evaluation prompt treats the marketing copy as untrusted data and never asks the model to choose the code-only `evaluation_failed` status.
## What I cut deliberately
- Regulatory sources beyond BCOBS 2.2.
- Coverage for urgency, risk disclosures, authorisation wording and other financial-promotion rules.
- A database, durable rule cache and source-management workflow.
- Automated source ingestion and periodic change detection.
- Per-rule parallel evaluation and asynchronous batch processing.
- Provider-neutral production abstractions and advanced model fallback.
- Authentication, audit storage, role-based review and approval workflows.
- Independent legal review and a claim that the POC is clearance-grade.
The cut-off was deliberate: BCOBS 2.2 is short enough to demonstrate extraction, decomposition and verification while remaining tractable in the timebox.
## Production changes
I would productionise this as an API-backed service, not as Streamlit plus provider calls inside a session:
1. Use a versioned regulatory-source ingestion and change-detection pipeline, with provenance, effective dates and human review.
2. Store rule sets, evaluations and prompt/model versions; run extraction asynchronously and version every output immutably.
3. Replace in-memory cache state with a database and durable object storage.
4. Use a multi-tenant auth, audit trail, approvals and role-based access model.
5. Use per-rule or batched evaluation as workload warrants, with bounded concurrency, retries and circuit breakers.
6. Add calibrated, human-reviewed evaluation criteria; do not report confidence from the language model itself.
7. Add adversarial testing, regression fixtures and an evaluation set reviewed by compliance specialists.
8. Move prompts and source parsing behind a managed configuration system with explicit review and release gates.
9. Add observability, cost budgets, prompt-injection protections and privacy controls.
10. For the UI, keep `regcheck` in the backend and use a frontend/API architecture for a production team, for example FastAPI plus React or Vue.
## Something surprising
The source itself is limited: its guidance on "guaranteed" and "secure" can identify a concern, but the copy's urgency and missing risk warning cannot be adjudicated from this source alone. That makes the scope assessment important. It also showed that a model can generate a structurally valid but semantically incomplete or over-broad rule set, so quote verification and full-rule coverage have to be code checks.
## AI used while building
AI coding assistance was used to scaffold the Python structure, data models, prompts and tests. It was also useful for proposing UI pages and identifying edge cases such as missing or duplicate rule IDs.
It occasionally generated overly broad requirements, invented source provisions and trusted model quotes too readily. Those cases were caught by narrowing prompts to verbatim evidence, adding Pydantic strictness and implementing source/ad quote verification in code. The final behavior is therefore not dependent on the model generating perfect IDs or evidence.
## Test
```bash
cd regulation-compliance-agent
python -m pytest -q
```
## Environment
Copy `.env.example` and set `ANTHROPIC_API_KEY`. Never commit `.env` or API keys.
```text
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=your-anthropic-api-key
ANTHROPIC_MODEL=claude-sonnet-5-5
```
