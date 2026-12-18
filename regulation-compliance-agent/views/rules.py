"""Page 1: extract rules from the source and review each one."""

import pandas as pd
import streamlit as st

from regcheck.extract import extract_rules
from regcheck.llm import LLMError
from regcheck.validation import InputError
from views.common import current_rule_set, get_llm, page_header, plain, shorten, sidebar_status, source_text


def starting_ticks(key: str, ticks: list[bool]) -> list[bool]:
    """The ticks as they were when the page was opened, for the table's input.

    Streamlit resets a table whose input changes, which loses the next click. So saved ticks are
    not fed back while the page stays open; app.py clears this store when the page changes.
    """
    return st.session_state["table_ticks"].setdefault(key, ticks)


client = get_llm()
page_header("1 · Extracted rules", client)

source = source_text()
rule_set = current_rule_set(client)

left, right = st.columns([3, 2])
with right:
    with st.expander("Source text (FCA Handbook)", expanded=rule_set is None):
        st.text(source)
with left:
    st.write(
        "An LLM turns BCOBS 2.2 and 2.3 into atomic, testable rules. Code then assigns IDs and checks "
        "each quote, provision number and rule/guidance label against the source."
    )
    first_run = rule_set is None  # afterwards the button is quieter: each click is a paid call
    if st.button(
        "Extract rules" if first_run else "Re-extract rules",
        type="primary" if first_run else "secondary",
    ):
        with st.spinner("Extracting rules. This usually takes 30 to 80 seconds…", show_time=True):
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
rules_key = f"rules_table_{rule_set.created_at.isoformat()}"  # no edits carried to a new extraction
table = pd.DataFrame(
    {
        "Use": starting_ticks(rules_key, [r.included for r in rule_set.rules]),
        "ID": [r.rule_id for r in rule_set.rules],
        "Provision": [r.provision_id for r in rule_set.rules],
        "Type": ["Rule" if r.provision_type == "R" else "Guidance" for r in rule_set.rules],
        "Verified": ["✅" if r.grounded else "❌" for r in rule_set.rules],
        "Requirement": [r.requirement for r in rule_set.rules],
    }
)
edited = st.data_editor(
    table,
    hide_index=True,
    width="stretch",
    row_height=95,  # room for the requirement to wrap
    column_config={
        "Use": st.column_config.CheckboxColumn(width=65),
        "ID": st.column_config.TextColumn(width=42),
        "Provision": st.column_config.TextColumn(width=115),
        "Type": st.column_config.TextColumn(width=75),
        "Verified": st.column_config.TextColumn(width=70),
        "Requirement": st.column_config.TextColumn(width=235),  # a set width makes it wrap
    },
    disabled=["ID", "Provision", "Type", "Requirement", "Verified"],
    key=rules_key,
)
for rule, use in zip(rule_set.rules, edited["Use"]):
    rule.included = bool(use)
sidebar_status(client)  # after the edits above, so the active-rule count is current
st.caption(
    "Every rule is checked unless you untick **Use**. Excluding any rule makes the result a partial assessment. "
    "There is no need to exclude rules that do not apply: the check marks them as not applicable and says why."
)

if rule_set.gaps:
    st.subheader(f"Provisions without a rule ({len(rule_set.gaps)})")
    st.write(
        "Code compared the source with the rules above. Many provisions need no rule, for example "
        "definitions and cross-references, but one may have been missed. Until each is ticked as "
        "reviewed, a check cannot end in “No concerns identified”. Double-click a cell to read long text in full."
    )
    gaps_key = f"gaps_table_{rule_set.created_at.isoformat()}"
    reviewed = st.data_editor(
        pd.DataFrame(
            {
                "Reviewed": starting_ticks(gaps_key, [g.reviewed for g in rule_set.gaps]),
                "Provision": [g.reference for g in rule_set.gaps],
                "Why the model skipped it": [g.model_reason or "⚠️ No reason given" for g in rule_set.gaps],
                "Source text": [g.text for g in rule_set.gaps],
            }
        ),
        hide_index=True,
        width="stretch",
        row_height=115,
        column_config={
            "Reviewed": st.column_config.CheckboxColumn(width=95),
            "Provision": st.column_config.TextColumn(width=115),
            "Why the model skipped it": st.column_config.TextColumn(width=170),
            "Source text": st.column_config.TextColumn(width=215),
        },
        disabled=["Provision", "Why the model skipped it", "Source text"],
        key=gaps_key,
    )
    for gap, done in zip(rule_set.gaps, reviewed["Reviewed"]):
        gap.reviewed = bool(done)

st.subheader("Inspect a rule")
chosen = st.selectbox(
    "Rule",
    rule_set.rules,
    format_func=lambda r: f"{r.rule_id} · {r.provision_id} · {shorten(r.requirement, 70)}",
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
