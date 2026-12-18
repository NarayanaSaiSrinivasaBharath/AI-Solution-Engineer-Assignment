"""Page 1: extract rules from the source and review each one."""

import pandas as pd
import streamlit as st

from regcheck.extract import extract_rules
from regcheck.llm import LLMError
from regcheck.validation import InputError
from views.common import current_rule_set, get_llm, page_header, plain, sidebar_status, source_text

client = get_llm()
page_header("1 · Rules extracted from BCOBS 2.2 and 2.3", client)

source = source_text()
rule_set = current_rule_set(client)

left, right = st.columns([3, 2])
with right:
    with st.expander("Source text (FCA Handbook, BCOBS 2.2 and 2.3)", expanded=rule_set is None):
        st.text(source)
with left:
    st.write(
        "An LLM turns the source into atomic, testable rules. Code then assigns IDs and checks "
        "each quote, provision number and rule/guidance label against the source."
    )
    if st.button("Extract rules" if rule_set is None else "Re-extract rules", type="primary"):
        with st.spinner("Extracting rules…"):
            try:
                rule_set = extract_rules(client, source)
                st.session_state["rule_set"] = rule_set
                st.session_state.pop("report", None)
                st.rerun()
            except (LLMError, InputError) as exc:
                st.error(f"Extraction failed: {exc}")

if rule_set is None:
    sidebar_status(client)
    st.info("No rules yet. Click **Extract rules**.")
    st.stop()

flagged = [r for r in rule_set.rules if not r.grounded]
if flagged:
    details = "\n".join(f"- {r.rule_id}: {plain(issue)}" for r in flagged for issue in r.verification_issues)
    st.warning(
        f"These rules failed source verification. Review or untick them before relying on them.\n{details}"
    )

st.subheader(f"{len(rule_set.rules)} rules")
table = pd.DataFrame(
    {
        "Use": [r.included for r in rule_set.rules],
        "ID": [r.rule_id for r in rule_set.rules],
        "Provision": [r.provision_id for r in rule_set.rules],
        "Type": ["Rule" if r.provision_type == "R" else "Guidance" for r in rule_set.rules],
        "Requirement": [r.requirement for r in rule_set.rules],
        "Verified": ["✅" if r.grounded else "❌" for r in rule_set.rules],
    }
)
edited = st.data_editor(
    table,
    hide_index=True,
    width="stretch",
    disabled=["ID", "Provision", "Type", "Requirement", "Verified"],
    key=f"rules_table_{rule_set.created_at.isoformat()}",  # no edits carried to a new extraction
)
for rule, use in zip(rule_set.rules, edited["Use"]):
    rule.included = bool(use)
sidebar_status(client)  # after the edits above, so the active-rule count is current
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
    if chosen.grounded:
        st.markdown("Quote, provision and rule/guidance label match the source ✅")
    for issue in chosen.verification_issues:
        st.markdown(f"❌ {plain(issue)}")
with b:
    st.markdown("**How it will be tested**")
    st.markdown(f"**Requirement:** {plain(chosen.requirement)}")
    st.markdown(f"**Test question:** {plain(chosen.test_question)}")
    st.markdown(f"**Applies when:** {plain(chosen.applies_when)}")
    st.markdown(f"**Evidence needed beyond the copy:** {plain(chosen.evidence_needed or 'none')}")

st.page_link("views/check.py", label="Next: check some copy →")
