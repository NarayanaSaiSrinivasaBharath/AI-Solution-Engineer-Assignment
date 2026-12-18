"""Page 4: the pipeline, prompts and validation, for the walkthrough."""

import streamlit as st

from regcheck.prompts import PROMPTS_DIR, load_prompt
from regcheck.validation import InputError
from views.common import get_llm, page_header, sidebar_status
from regcheck.evaluate import DEFAULT_PROMPT as EVAL_PROMPT
from regcheck.extract import DEFAULT_PROMPT as EXTRACT_PROMPT

client = get_llm()
page_header("How it works", client)
sidebar_status(client)

st.markdown(
    """
**Stage A: extract (run once per source/prompt/model)**
`source text → LLM → rules → code assigns R01… → code verifies each citation → code lists provisions without a rule`

**Stage B: evaluate (run per ad)**
`ad + active rules → LLM → findings → code checks coverage → code verifies each evidence quote → code sets the overall assessment → report`

**What code checks, so the model is never trusted on its own word**
- Rule IDs are assigned by code, never by the model.
- Every source quote must appear verbatim in the provision it cites, and the rule/guidance label must match the source. Otherwise the rule is flagged.
- Every provision of the source is compared with the rules. One without a rule is listed, and must be reviewed before any reassuring result.
- Every rule must get exactly one finding. A missing or contradictory one becomes `evaluation_failed`, never a pass.
- Unknown rule IDs are dropped and listed.
- Every evidence quote must be meaningful and appear in the copy. "No concern" without one becomes `evaluation_failed`. A concern about something missing may have no quote, and is flagged.
- "Not applicable" is compared with the source and the copy. One that looks doubtful needs a person to decide, and blocks a reassuring result.
- All rules are checked by default. If the reviewer excludes any, the result is labelled a partial assessment and lists them.
- The overall assessment is set by code. Copy judged out of scope never gets a reassuring result.
- Results are withheld if the selected rules change.
- Output that doesn't match the schema is rejected loudly.

**What it does not do:** it gives no confidence score and no legal conclusion, and the same copy can get a different result on another run. A
"no concern identified" is not a clearance. See `DECISIONS.md` and the README.
"""
)

st.subheader("Prompts (the exact files sent to the model, minus design comments)")
for name in (EXTRACT_PROMPT, EVAL_PROMPT):
    with st.expander(f"{name}.md"):
        try:
            st.code(load_prompt(name).template, language="markdown", wrap_lines=True)
        except InputError as exc:
            st.error(str(exc))
st.caption(f"Prompt files live in `{PROMPTS_DIR.name}/`; the file name is the prompt version.")
