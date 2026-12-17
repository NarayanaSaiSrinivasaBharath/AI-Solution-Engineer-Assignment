"""Page 1: extract rules from the source and review each one."""

import pandas as pd
import streamlit as st

from regcheck.extract import extract_rules
from regcheck.llm import LLMError
from views.common import current_rule_set, get_llm, page_header, sidebar_status, source_text

client = get_llm()
page_header("1 · Rules extracted from BCOBS 2.2", client)
sidebar_status(client)

source = source_text()
rule_set = current_rule_set(client)

left, right = st.columns([3, 2])
with right:
    with st.expander("Source text (FCA Handbook, BCOBS 2.2)", expanded=rule_set is None):
        st.text(source)
with left:
    st.write(
        "An LLM turns the source into atomic, testable rules. Code then assigns IDs and checks "
        "each source quote really appears in the text."
    )
    if st.button("Extract rules" if rule_set is None else "Re-extract rules", type="primary"):
        with st.spinner("Extracting rules…"):
            try:
                rule_set = extract_rules(client, source)
                st.session_state["rule_set"] = rule_set
                st.session_state.pop("report", None)
                st.rerun()
            except LLMError as exc:
                st.error(f"Extraction failed: {exc}")

if rule_set is None:
    st.info("No rules yet. Click **Extract rules**.")
    st.stop()

unverified = [r.rule_id for r in rule_set.rules if not r.quote_verified]
if unverified:
    st.warning(
        f"Source quote NOT found verbatim for {', '.join(unverified)}. The rule may be wrong or "
        "paraphrased. Review it, or untick it, before relying on it."
    )

st.subheader(f"{len(rule_set.rules)} rules")
table = pd.DataFrame(
    {
        "Use": [r.included for r in rule_set.rules],
        "ID": [r.rule_id for r in rule_set.rules],
        "Provision": [r.provision_id for r in rule_set.rules],
        "Type": ["Rule" if r.provision_type == "R" else "Guidance" for r in rule_set.rules],
        "Requirement": [r.requirement for r in rule_set.rules],
        "Quote in source": ["✅" if r.quote_verified else "❌" for r in rule_set.rules],
    }
)
edited = st.data_editor(
    table,
    hide_index=True,
    use_container_width=True,
    disabled=["ID", "Provision", "Type", "Requirement", "Quote in source"],
    key="rules_table",
)
for rule, use in zip(rule_set.rules, edited["Use"]):
    rule.included = bool(use)
st.caption("Untick **Use** to exclude a rule from the check.")

st.subheader("Inspect a rule")
chosen = st.selectbox(
    "Rule",
    rule_set.rules,
    format_func=lambda r: f"{r.rule_id} · {r.provision_id}",
)
a, b = st.columns(2)
with a:
    st.markdown("**What the source says**")
    st.code(chosen.source_quote, language=None, wrap_lines=True)
    st.markdown("Verified in source ✅" if chosen.quote_verified else "Not found in source ❌")
with b:
    st.markdown("**How it will be tested**")
    st.markdown(f"**Requirement:** {chosen.requirement}")
    st.markdown(f"**Test question:** {chosen.test_question}")
    st.markdown(f"**Applies when:** {chosen.applies_when}")
    st.markdown(f"**Evidence needed beyond the copy:** {chosen.evidence_needed or 'none'}")

st.page_link("views/check.py", label="Next: check some copy →")
