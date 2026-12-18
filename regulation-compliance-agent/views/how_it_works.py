"""Page 4: the pipeline, prompts and validation, for the walkthrough."""

import streamlit as st

from regcheck.prompts import PROMPTS_DIR, load_prompt
from views.common import get_llm, page_header, sidebar_status
from regcheck.evaluate import DEFAULT_PROMPT as EVAL_PROMPT
from regcheck.extract import DEFAULT_PROMPT as EXTRACT_PROMPT

client = get_llm()
page_header("How it works", client)
sidebar_status(client)

st.markdown(
    """
**Stage A: extract (run once per source/prompt/model)**
`source text → LLM → rules → code assigns R01… → code verifies each citation`

**Stage B: evaluate (run per ad)**
`ad + active rules → LLM → findings → code checks coverage → code verifies each evidence quote → code sets the overall assessment → report`

**What code checks, so the model is never trusted on its own word**
- Rule IDs are assigned by code, never by the model.
- Every source quote must appear verbatim in the provision it cites, and the rule/guidance label must match the source. Otherwise the rule is flagged.
- Every rule must get exactly one finding. A missing or contradictory one becomes `evaluation_failed`, never a pass.
- Unknown rule IDs are dropped and listed.
- Every evidence quote must appear in the copy. A "concern" or "no concern" with no verified quote is flagged.
- The overall assessment is set by code. Copy judged out of scope never gets a reassuring result.
- Results are withheld if the selected rules change.
- Output that doesn't match the schema is rejected loudly.

**What it does not do:** it gives no confidence score and no legal conclusion. A
"no concern identified" is not a clearance. See `DECISIONS.md` and the README.
"""
)

st.subheader("Prompts (the exact files sent to the model, minus design comments)")
for name in (EXTRACT_PROMPT, EVAL_PROMPT):
    with st.expander(f"{name}.md"):
        st.code(load_prompt(name).template, language="markdown", wrap_lines=True)
st.caption(f"Prompt files live in `{PROMPTS_DIR.name}/`; the file name is the prompt version.")
