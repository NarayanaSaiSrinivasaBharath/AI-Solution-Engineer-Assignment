# Decision log

Each entry records what was chosen, why, the main alternative and the trade-off accepted.
Updated at every checkpoint.

| # | Decision | Why | Alternative | Trade-off accepted |
|---|---|---|---|---|
| 1 | Python + Streamlit | Fast, inspectable UI in one language | React + FastAPI | Less frontend flexibility |
| 2 | Direct provider SDK behind one `generate()` seam (`regcheck/llm.py`) | Two structured calls don't justify a framework; fewer layers to debug and explain | LangChain | Some provider-specific code; no free provider swapping |
| 3 | LangGraph excluded | No branching workflow, persistence or resumable approval steps in a POC | LangGraph | Would revisit for production human-approval workflows |
| 4 | Separate LLM-facing and code-side models | The model must not control rule IDs, verification results or the `evaluation_failed` status | One shared model | Two layers of models to maintain |
| 5 | LLM-facing models use `extra="forbid"` | Schema drift (e.g. the model adding `quote_verified`) fails loudly | Ignore extra fields | Slightly more retries if a model adds chatter fields |
| 6 | Rule IDs assigned by code | Deterministic and unique; a guard, not a prompt instruction | Ask the model for IDs | None significant |
| 7 | Extract once, evaluate many | Rules don't change per ad; saves cost and time | Re-extract per ad | Must detect stale rules (see 8) |
| 8 | Rule set keyed by source hash + prompt version + model + schema version; held in session state | Any of the four can change the rules | Disk cache | Rules are lost on browser refresh (~30 s re-extraction) |
| 9 | Single-call evaluation (all rules in one real-time call) + coverage check | A reviewer is waiting, and ~10 short rules fit easily in one prompt; cheapest and simplest | Parallel per-rule calls; Message Batches API (async) | Halo effect: one strong concern can colour other findings. Per-rule calls at larger scale; Batches API for overnight bulk re-screening |
| 10 | Missing rule in model output → `evaluation_failed`, never a pass | Schema-valid ≠ complete; silence must not read as compliance | Trust the output | Some runs show failures that need a retry |
| 11 | No model "confidence" field | Self-reported confidence is poorly calibrated | Confidence score | Reviewers prioritise by status, not by score |
| 12 | Report-level `scope_assessment` | Some ads (e.g. investment returns) fall outside a payment-services source | Rule-level `not_applicable` only | One extra output field |
| 13 | `FakeLLM` fixtures for tests and keyless demo, clearly labelled | No API key during development; tests must be offline and deterministic | Mocks in each test | Fixture output is not model output and must never be presented as such |
| 14 | Source is BCOBS 2.2 only (9 short provisions), one extraction call | Fits one prompt; covers misleading claims and "guaranteed" wording from the example ad | Whole of PS22/9 Consumer Duty | The example ad's urgency and missing-risk-warning faults are not covered by this source; scope_assessment must say so |
| 15 | Prompts live in `prompts/` as versioned files; the filename is the version | Reviewable, diffable, and the version feeds the cache key | Prompts inline in code | Changing a prompt means adding a file |
| 16 | Quote verification by code (whitespace/typography-insensitive substring) | The model's quotes are claims, not facts; unverified rules stay visible but flagged | Trust the model | A paraphrased quote shows as unverified even if the rule is right |
| 17 | Structured output via tool use (automatic tool choice), then Pydantic validation | Schema-constrained answer, our own check still applies | Free-text JSON parsing | Ties the adapter to the Anthropic tool-use API and depends on the model calling the provided tool |
| 18 | Dependencies: pydantic, pytest are MUFG-Adopt. anthropic, streamlit, python-dotenv have no ratified category in the MUFG tech-stack list | Interview exercise on public data, not a MUFG service | n/a | Would need architecture-team ratification before any production use |
| 19 | Evaluation prompt treats the ad as untrusted data and omits source quotes and verification flags | An ad could contain instructions; the model only needs the testable fields | Send full rules | Slightly less context for the model |
| 20 | Coverage check: missing rule -> `evaluation_failed`; unknown/duplicate IDs dropped and listed in `coverage_issues` | Schema-valid output can still be incomplete (decision 10) | Trust the output | Some runs need a retry |
| 21 | Evidence quotes verified against the ad; a `potential_concern` without a verified quote is flagged | Stops invented evidence reading as proof | Trust quotes | Paraphrased quotes show as unverified |
| 22 | Rules whose source quote failed verification are still evaluated, with a coverage note | Silent exclusion would hide them; the reviewer decides | Auto-exclude | Possibly wrong rules appear in a report |
| 23 | Single-page Streamlit flow: rules -> copy -> findings, one expander per rule/finding | Reviewer sees every rule, the validation marks and the reasoning without navigation | Multi-page app | Long page with many rules |
| 24 | Fixture mode shows a banner on the page and above the findings | Canned output must never pass as model output (decision 13) | Silent fixtures | Slightly noisy keyless demo |
| 25 | UI shows verification marks (✅/❌) for source quotes and ad evidence, and lists `coverage_issues` | Validation must be explicit, not hidden in logs | Show only the final status | More text per finding |
| 26 | Stay with Streamlit, split into pages (`st.navigation`, `views/`) instead of one long page | Brief asks for a simple UI that shows reasoning; React would add a backend and a second language for no gain in what the reviewer evaluates | React + FastAPI | Less UI polish. Production would be a Vue 3 app (MUFG frontend standard) on an API, reusing `regcheck` unchanged |
| 27 | Results page highlights verified evidence in the ad and shows status counts | A reviewer sees at a glance where each finding comes from | Plain list | Highlighting is by text match, so it only marks verified quotes |

## Terminology

"Single-call evaluation" (decision 9) means one normal, synchronous API call covering all rules.
It is **not** the Message Batches API, which is asynchronous, about 50% cheaper and has no guaranteed
response time. That suits overnight work, not a reviewer waiting on screen.
