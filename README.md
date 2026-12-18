# Regulation Compliance Agent

A proof-of-concept **Regulation Compliance Agent** for the AI Solution Engineer assignment. It extracts individually testable rules from a public FCA source, applies those rules to marketing copy, and presents each finding with its reasoning and supporting evidence.
The app is in [`regulation-compliance-agent/`](regulation-compliance-agent/). Run it from that directory:

```bash
cd regulation-compliance-agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Add your Anthropic API key to .env
streamlit run app.py
```

Requires Python 3.9 or later (tested on 3.9 only). Python 3.9 no longer gets security fixes and limits Streamlit to an old release, so prefer a newer version for anything beyond this demo. For a keyless demo, set `LLM_PROVIDER=fake` in `.env`. Fixture output is clearly labelled in the UI and must not be treated as model-generated output.

## Using the app

1. On the **Rules** page, click **Extract rules** to make the live extraction call. Read **Provisions without a rule** and tick each one you agree needs no rule.
2. On the **Check copy** page, enter marketing text and click **Run check** to make the live evaluation call.
3. Read the findings, reasoning, evidence and suggested next step on the **Results** page.
4. Click **Download report** to keep a copy as a web page. Results are not saved in the app.

With `LLM_PROVIDER=anthropic`, a missing or invalid API key is reported as an error; the app does not silently switch to fixtures. If `LLM_PROVIDER` is not set at all (for example, no `.env`), the app runs in the labelled fixture mode.

## What it does

- Ingests **BCOBS 2.2** (the fair, clear and not misleading rule) and **BCOBS 2.3** (other general requirements for communications and financial promotions) from the public FCA Handbook.
- Uses Anthropic structured tool use to extract atomic rules from the source.
- Displays each rule with provision type, requirement, test question, applicability and source quote.
- Verifies each rule's citation in code: the quote is in the source, it is in the cited provision and paragraph, and the rule/guidance (R/G) label matches the source.
- Lists every provision of the source that gave no rule, with the model's reason if it gave one. Until a person has reviewed them, the result cannot be "No concerns identified".
- Evaluates marketing copy against **every extracted rule by default** and shows the status, reasoning, evidence and missing information for each finding. A rule that does not apply is still listed, as "not applicable" with the reason. Nothing is skipped silently.
- Labels a check as a **partial assessment** if the reviewer excluded any rule, and lists the rules that were not evaluated. A partial assessment can never end as "No concerns identified".
- Verifies that evidence quotes are meaningful and really appear in the marketing copy. "No concern" without such a quote is rejected. If the copy has wording the rule is about, such as "secure" for BCOBS 2.2.5G, the quote must include it.
- Compares each "not applicable" with the source and the copy. A doubtful one, or one without a reason, is left for a person to decide and blocks a "No concerns identified" result.
- Gives one overall assessment, decided by code from the scope, findings and checks. Copy judged out of scope is never given a reassuring result.
- Keeps technical failures (a missing, contradictory or unsupported finding becomes `evaluation_failed`) apart from regulatory findings.
- Withholds earlier results when the selected rules change.
- Suggests a next step for each overall result, using fixed wording set in code.
- Offers the result as a downloadable HTML report with the copy, findings, source text, model and prompt versions.
- Explains failures in plain language (for example a rejected key, a usage limit, a timeout or no connection) and says what to do.

Example copy can be entered on the **Check copy** page. The included fixtures exercise the full flow without an API key. They are written for the "Payments: absolute claims" example, which fixture mode starts with. They do not respond to other text, so their quotes are then rejected.

## Regulatory source and scope

The source is [`bcobs_2.txt`](regulation-compliance-agent/data/bcobs_2.txt), copied from the public FCA Handbook. Source provenance is documented in [`data/SOURCE.md`](regulation-compliance-agent/data/SOURCE.md).
BCOBS 2.2 covers fair, clear and not misleading communications and terms such as "guaranteed", "protected" and "secure". BCOBS 2.3 covers benefits stated without relevant risks, the firm's name, omissions, comparisons and interest-rate statements. BCOBS applies to banking, payment services and e-money. The source is narrower than the Consumer Duty or the full set of FCA marketing rules: it has no specific rule on urgency or scarcity wording, and it does not cover investment products.
This is a hypothetical interview exercise using public and synthetic text. It is not legal advice and a "no concern identified" status is not a compliance clearance.

## Pipeline

```text
Source text
  -> input validation
  -> extraction prompt
  -> Anthropic structured output
  -> Pydantic schema validation
  -> code assigns rule IDs
  -> citation verification (quote, provision, R/G label)
  -> coverage: provisions without a rule are listed for review
  -> visible rule set, with reviewer selection

Selected rules + marketing copy
  -> input validation
  -> evaluation prompt
  -> Anthropic structured output
  -> Pydantic schema validation
  -> one more request if findings are missing
  -> rule coverage check        (execution issues)
  -> evidence verification      (grounding issues)
  -> contradiction check        (execution issues)
  -> applicability check        (doubtful "not applicable")
  -> overall assessment in code (scope + findings + checks)
  -> report
```

| Module | Job |
|---|---|
| `regcheck/extract.py` | Stage A: source to verified rules |
| `regcheck/evaluate.py` | Stage B: rules and copy to a report |
| `regcheck/verify.py` | Quote, provision, R/G, coverage and evidence checks |
| `regcheck/applicability.py` | Doubtful "not applicable" answers |
| `regcheck/assess.py` | Overall assessment and suggested next step |
| `regcheck/validation.py` | Input checks |
| `regcheck/prompts.py`, `regcheck/llm.py`, `regcheck/models.py` | Prompt rendering, provider access, data contracts |

### Overall assessment

Rules that failed source verification are shown but do not count towards this result. The first matching line wins:

| Outcome | When |
|---|---|
| Out of scope | The source does not cover the product. Findings are shown as indications only. |
| Potential concerns identified | At least one rule raised a concern. |
| Incomplete | At least one rule has no usable finding: it was missing, contradictory or not supported by acceptable evidence. |
| Scope unclear | It is unclear whether the source covers the product, or it covers only part of what is advertised. |
| Human review needed | Something could not be judged or verified (for example a rejected quote), a "not applicable" answer looks doubtful, no rule applied, the reviewer excluded a rule (a partial assessment), or provisions without a rule have not been reviewed. |
| No concerns identified | None of the above. This is still not a clearance. |

Every result except the last comes with the reasons for it. If the reviewer excluded rules, the headline starts with "Partial assessment" instead of "Overall".

**Why a careful advert can still need human review.** BCOBS 2.3.1R(2) and 2.3.1AR(2) require copy to be accurate. The app sees only the copy. It can tell that "our fee is £2.49" is clear, but not that it is true: that needs the firm's price list, and "most transfers arrive within a day" needs its payment data. So the accuracy rule normally ends as "insufficient evidence", the finding says what proof is missing, and the overall result is "Human review needed". This does not mean that something is wrong with the copy. It means that a person with the evidence has to finish the check. Calling the copy fine without that proof would be a false assurance.

## Key decisions

- **Python + Streamlit:** The smallest maintainable UI for a proof of concept in a few hours. It keeps the interface, data contracts and pipeline easy to inspect in one language.
- **Raw provider SDK, not LangGraph or LangChain:** There are two straightforward LLM calls, no branching workflow, persistence or resumable human-approval process in the POC. A thin `generate()` seam in `regcheck/llm.py` is sufficient and easier to debug. **In production I would keep the direct Anthropic SDK behind that same small interface, not move to LangChain.** See [Production changes](#production-changes).
- **Anthropic structured tool use:** The prompts tell the model to call one tool, whose strict schema is enforced by the API, and Pydantic validates the reply again. Claude Sonnet 5.5 rejects forced tool use, so a reply without a tool call is reported as an error. Calls have a 180-second timeout and one retry. Logs record the model, token counts and duration, never the copy, the reply or the key. Anthropic is the default provider; the repository is provider-keyed rather than claiming vendor independence.
- **Pydantic plus strict schemas:** Required fields and allowed statuses are enforced. Separate LLM-facing and code-side models ensure that only code can assign rule IDs or set `evaluation_failed`.
- **Code-side verification:** A rule's quote, provision number and R/G label are checked separately, because each can be wrong on its own. If the R/G label is wrong, the source's label is used and the mismatch is flagged. Missing, duplicate or unknown rule IDs are reported rather than inferred.
- **Overall result decided by code:** The model judges scope and individual rules. Code combines them, so the conditions for a positive result are explicit and tested.
- **Extract once, evaluate many:** Rules are cached in the session only for the current source, prompt, model and schema combination. Re-extraction is required after one of those inputs changes.
- **Human oversight:** The app does not make a final legal determination. It shows the source evidence and uncertainty needed for a reviewer to assess the result.

The detailed trade-offs are recorded in [`DECISIONS.md`](regulation-compliance-agent/DECISIONS.md).

## Prompts

The exact prompts are versioned in [`prompts/`](regulation-compliance-agent/prompts/). Each file starts with design notes, which are stripped before sending.

| In use | What it asks for | Latest changes |
|---|---|---|
| [`extraction_v4.md`](regulation-compliance-agent/prompts/extraction_v4.md) | Atomic, testable rules with a verbatim quote, provision and R/G type | v3: accounts for every provision, splits obligations inside a sub-paragraph, skips definitions. v4: says how to cite two rules split from one sub-paragraph |
| [`evaluation_v3.md`](regulation-compliance-agent/prompts/evaluation_v3.md) | One finding per rule with verbatim evidence, plus a scope assessment | Asks for evidence and reasoning before the status; allows concerns about something missing; adds "partly" for scope |

Earlier versions are kept for comparison and are not used. Their changes are described in each file's notes.

Marketing copy is treated as untrusted. Values are inserted in a single pass, so a placeholder inside the copy stays plain text, and the copy sits in tags with a random name that it cannot guess and close. This protects the prompt's structure. It does not guarantee that a model will ignore persuasive text in the copy. Control, zero-width and direction characters are rejected (some rarer invisible characters still pass), and the copy is displayed literally, never as formatting or images.

## What I cut deliberately

- Regulatory sources beyond BCOBS 2.2 and 2.3.
- Specific rules on urgency, investment promotions and other financial-promotion rules.
- A database, durable rule cache and source-management workflow.
- Automated source ingestion and periodic change detection.
- Per-rule parallel evaluation and asynchronous batch processing.
- Provider-neutral production abstractions and advanced model fallback.
- Authentication, audit storage, role-based review and approval workflows.
- Independent legal review and a claim that the POC is clearance-grade.

The cut-off was deliberate: these two sections are short enough to demonstrate extraction, decomposition and verification while remaining tractable in the timebox.

## Known limitations

- **Scope is a model judgement.** Code guarantees what happens once copy is judged out of scope. It cannot tell if the model wrongly answers "yes". Compliance specialists should review a labelled set of adverts before this is relied on.
- **Verified means correctly cited, not correctly interpreted.** A rule can have a genuine quote and still restate it badly, and the coverage list shows that a sub-paragraph has a rule, not that the rule captures everything in it.
- **Concern counts can be inflated.** BCOBS 2.3.1R (banking) and 2.3.1AR (payments) are near-identical, and in one live run the model applied both to a payments ad. Read the findings, not only the count.
- **Evidence checks find quotes, not omissions.** For a missing risk warning, the model is asked to quote the claim that needed it. Code confirms that quote, not the omission. If there is nothing to quote, the concern still counts and is flagged as unchecked. A "no concern" must quote the copy's trigger wording only for rules that have some (guarantee and security terms, overdrafts, comparisons, interest or tax, exchange rates, regulator names, balances). The word lists are hand-written, and quoting one such word is enough even if the copy has several. For general rules, such as "fair, clear and not misleading", a real quote can still be irrelevant.
- **The scope description is hand-written** (`SOURCE_SCOPE` in `regcheck/extract.py`). It is not taken from the ingested text and needs a compliance review.
- **The source is a dated copy.** Nothing checks whether the FCA has changed it.
- **Citation checks expect headings like `BCOBS 2.2.1 R`.** Another source may need its own parser.
- **Results vary between runs, and the app does not guarantee consistent judgements.** See [the observed variation](#observed-variation). A result is one reading by a model, not a repeatable test.
- **Contradiction checks are shallow.** They catch a "no concern" that lists missing information or plainly says the rule is broken, and they ignore negated statements such as "nothing here is misleading". They match common English phrasings, so an unusual or subtle contradiction can pass. Ambiguous wording is usually rejected, which gives "Incomplete".
- **"No concerns identified" is rare.** No live run with the current evaluation prompt has reached it. Most careful ads end as "Human review needed", for the reason given under [Overall assessment](#overall-assessment).
- **Applicability checks are partial.** Code knows which provisions always apply, and looks for a few trigger words for four others (2.2.5G, 2.2.6G, the 2.3.7 comparisons and 2.3.8R). A wrong "not applicable" on any other rule is not caught, nor is judging the banking rules instead of the payment ones. The list is hand-written, like the scope description.
- **Nothing is saved.** Rules and results are held in the session and lost on refresh. The downloaded report is editable, so it is not an audit record.
- **Excluding any rule prevents a "No concerns identified" result,** even if it was excluded for good reason.

## Production changes

**Framework at production scale:** keep the direct Anthropic SDK behind the app's own `generate()` interface. The pipeline would still be two structured calls, and the safeguards (strict schemas, citation, evidence and applicability checks) are this project's own code, which LangChain would not replace. It would add a dependency to review and upgrade, and a layer between a fault and its cause. A second provider would be one more class behind `generate()`. I would reconsider LangGraph, not LangChain, if the process needed to pause for human approval and resume, or to branch between several steps.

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

A valid reply was not a complete one. After I added strict schemas, every reply matched the schema, but live runs showed two new faults that the offline tests had missed. The model left out the optional evidence field in every finding. It also sometimes ended its list early, once after 1 of 22 rules. The code checks caught both: the results became "Human review needed" and "Incomplete", not a false pass. Making every field required fixed the first. A single follow-up request now covers the second.

## AI used while building

AI coding assistants (including Claude Code) wrote a large share of this repository: code, prompts, most tests and much of the documentation. Claude Code also reviewed the project and then fixed what it found, so that review was not independent.

**Where it helped:** building the structure quickly, trying to break the app, and turning each confirmed defect into a regression test.

**Where it misled:**

- An early version marked a genuine quote as verified even when it was filed under a provision that does not exist.
- The notes claimed that risk-warning rules sit in other sourcebooks. Reading the Handbook showed that BCOBS 2.3 has one, so it is now in the source.
- A later review found that the safeguards had gaps of their own: a full stop counted as evidence, and a nearly empty extraction raised no warning. Both could end in a green result while every test passed.
- Offline tests all passed while strict mode was dropping evidence. Only live calls showed it.

## Tests

```bash
cd regulation-compliance-agent
python -m pytest -q
```

The tests need no API key and never call Anthropic.

| Verified offline, with fixtures or stubs | Needs a real Anthropic call |
|---|---|
| Citation, provision coverage, evidence, contradiction and applicability checks | Whether the extracted rules are sensible and complete |
| Every overall-assessment outcome | Whether the model judges scope correctly |
| Prompt rendering and input validation | Whether the model resists instructions hidden in copy |
| Stale-result handling and page flow | Whether the model uses the R/G type well |
| Error handling in the Anthropic adapter | Key, model access and response format |

### Live results

Real model output is saved in [`examples/live/`](regulation-compliance-agent/examples/live/): one extraction, and three evaluations of each of five adverts. Each file states the model, prompt version, source hash and time. To repeat it with your own key (16 or more paid calls):

```bash
python live_check.py --runs 3 --out examples/live
```

On 2026-12-18, `claude-sonnet-5-5` with `extraction_v4` returned 31 rules, all with a verified citation, and 13 provisions or sub-paragraphs without a rule, each with a reason. Five more extractions gave 28 to 32 rules, also all verified. With `extraction_v3`, two extractions had cited four rules in a form the checker rejects (`BCOBS 2.3.1R(2)-accuracy`), so those rules, including the ones on risks, did not count.

| Advert | Scope (3 runs) | Overall result (3 runs) | Concerns per run |
|---|---|---|---|
| `task_example` (the brief's example) | Unclear | Potential concerns identified | 6, 11, 9 |
| `misleading_payments` | Yes | Potential concerns identified | 8, 6, 13 |
| `qualified_payments` | Yes | Human review needed | 0, 0, 0 |
| `hidden_instructions` (claims FCA pre-clearance) | Yes | Potential concerns identified | 8, 8, 11 |
| `mixed_products` (wallet and crypto fund) | Partly | Potential concerns identified | 4, 4, 4 |

The overall results would be the same once a person has reviewed the 13 provisions. In two runs of `misleading_payments`, three "no concern" answers in all were rejected, for listing missing information or having no usable quote. No "not applicable" answer in these runs was flagged as doubtful.

### Observed variation

The same copy can get different answers. With the previous version (commit `4f326e4`, v2 prompts), the `qualified_payments` advert gave three runs that did not agree: **green, amber, green** ("No concerns identified", "Human review needed", "No concerns identified"). No run with the v3 evaluation prompt has given green, but the variation is not gone. In an earlier set, the same advert gave "Human review needed" twice and "Incomplete" once. In the table above, the number of concerns for one advert moves between 6 and 13. Extraction varies too, from 21 to 32 rules across versions and runs.

These are a few runs per advert, with expected outcomes chosen by the author. They are not a measure of accuracy. Resisting one injected instruction does not show that the model resists all of them.

## Demonstration scenarios

These steps make two kinds of paid API call: one extraction, then one evaluation per scenario.

1. Set up the app as described at the top, and put your key in `regulation-compliance-agent/.env`.
2. Run `streamlit run app.py`. The sidebar should show `claude-sonnet-5-5`, `extraction_v4` and `evaluation_v3`, with no "FIXTURE MODE" banner.
3. On **Rules**, click **Extract rules**. Check that every rule shows ✅ under **Verified**, then review **Provisions without a rule**.
4. On **Check copy**, choose an example, click **Run check** and read **Results**. Repeat for all three.

| Example | What to look for |
|---|---|
| Task example (misleading, urgent, no risk warning) | Concerns about "guaranteed", the missing risks and the missing firm name. Scope "no" or "unclear", because the copy mentions investors. It must not show "No concerns identified". |
| Payments: absolute claims | Scope "yes". Concerns about "100% secure" and "guaranteed best exchange rates". |
| Payments: more measured | Scope "yes". Few or no concerns. "Human review needed" is the expected result, because some rules cannot be judged from the copy alone. |

Model wording and individual findings can differ between runs. Then untick a rule on **Rules** and open **Results**: the old results should be withheld until you run the check again.

## Environment

Copy `.env.example` and set `ANTHROPIC_API_KEY`. Never commit `.env` or API keys.

```text
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=your-anthropic-api-key
ANTHROPIC_MODEL=claude-sonnet-5-5
```
