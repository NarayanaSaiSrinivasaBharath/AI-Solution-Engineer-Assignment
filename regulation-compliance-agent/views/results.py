"""Page 3: findings, with the reasoning and validation for each."""

import html
import re
from collections import Counter

import streamlit as st

from views.common import STATUS_LABEL, current_report, current_rule_set, get_llm, page_header, sidebar_status

client = get_llm()
page_header("3 · Results", client)
sidebar_status(client)

report = current_report()
rule_set = current_rule_set(client)
if report is None or rule_set is None:
    st.info("No results yet. Run a check first.")
    st.page_link("views/check.py", label="← Go to Check copy")
    st.stop()

ad_text: str = st.session_state.get("report_ad", "")
if is_fixture := client.model_name == "fake-fixtures":
    st.warning("FIXTURE OUTPUT: these findings are canned and unrelated to the copy.")

# ---- summary ----------------------------------------------------------------
counts = Counter(f.status for f in report.findings)
cols = st.columns(len(STATUS_LABEL))
for col, (status, label) in zip(cols, STATUS_LABEL.items()):
    col.metric(label, counts.get(status, 0))

scope = report.scope_assessment
if scope:
    msg = f"**Scope:** {scope.product_type}. Source covers it: **{scope.source_covers_product}**. {scope.note}"
    (st.info if scope.source_covers_product == "yes" else st.warning)(msg)

if report.coverage_issues:
    with st.expander(f"Validation notes ({len(report.coverage_issues)})", expanded=True):
        for issue in report.coverage_issues:
            st.write(f"- {issue}")
else:
    st.success("Validation: every rule has one finding and no checks failed.")

# ---- the copy, with verified evidence highlighted ----------------------------
st.subheader("The copy, with quoted evidence highlighted")
marked = html.escape(ad_text)
for finding in report.findings:
    for ev in finding.evidence:
        if ev.verified:
            pattern = re.compile(re.escape(html.escape(ev.quote)), re.IGNORECASE)
            marked = pattern.sub(lambda m: f"<mark>{m.group(0)}</mark>", marked)
st.markdown(f"<div style='padding:0.75rem;border:1px solid #ddd;border-radius:6px'>{marked}</div>", unsafe_allow_html=True)
if ad_text and not any(e.verified for f in report.findings for e in f.evidence):
    st.caption("No quoted evidence could be matched in this copy.")

# ---- findings -----------------------------------------------------------------
st.subheader("Findings")
only_issues = st.toggle("Show only concerns and failures", value=False)
rules_by_id = {r.rule_id: r for r in rule_set.rules}
for finding in report.findings:
    if only_issues and finding.status not in ("potential_concern", "evaluation_failed"):
        continue
    rule = rules_by_id.get(finding.rule_id)
    title = f"{STATUS_LABEL[finding.status]} · {finding.rule_id}"
    if rule:
        title += f" · {rule.provision_id}"
    with st.expander(title, expanded=finding.status in ("potential_concern", "evaluation_failed")):
        if rule:
            st.markdown(f"**Rule:** {rule.requirement}")
            st.markdown(f"**Test question:** {rule.test_question}")
        st.markdown(f"**Reasoning:** {finding.reasoning}")
        for ev in finding.evidence:
            st.markdown(f"- {'✅' if ev.verified else '❌ not found in copy'} “{ev.quote}”")
        if finding.missing_information:
            st.markdown(f"**Missing information:** {finding.missing_information}")
        if rule and not rule.quote_verified:
            st.caption("⚠️ This rule's source quote was not verified in the source.")
