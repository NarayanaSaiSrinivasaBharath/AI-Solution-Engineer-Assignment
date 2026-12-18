"""Page 2: enter marketing copy and run the check."""

import streamlit as st

from regcheck.evaluate import evaluate_ad
from regcheck.llm import LLMError
from regcheck.validation import InputError
from views.common import EXAMPLE_ADS, FIXTURE_AD, current_rule_set, get_llm, is_fixture, page_header, sidebar_status

client = get_llm()
page_header("2 · Check marketing copy", client)
sidebar_status(client)

rule_set = current_rule_set(client)
if rule_set is None:
    st.info("Extract the rules first.")
    st.page_link("views/rules.py", label="← Go to Rules")
    st.stop()

active = rule_set.included_rules
st.write(f"The copy will be checked against **{len(active)}** active rule(s).")
if rule_set.excluded_rules and active:
    st.warning(
        f"{len(rule_set.excluded_rules)} of {len(rule_set.rules)} rules are excluded, so the result will be a "
        "**partial assessment**. Tick them on the Rules page for a full check."
    )

first_example = FIXTURE_AD if is_fixture(client) else next(iter(EXAMPLE_ADS))
st.session_state.setdefault("ad_text", EXAMPLE_ADS[first_example])
example = st.selectbox("Start from an example", ["(write your own)", *EXAMPLE_ADS])
if example != st.session_state.get("_example_used"):
    st.session_state["_example_used"] = example
    if example in EXAMPLE_ADS:
        st.session_state["ad_text"] = EXAMPLE_ADS[example]

ad_text = st.text_area("Marketing copy (synthetic text only)", key="ad_text", height=160)

if st.button("Run check", type="primary", disabled=not active or not ad_text.strip()):
    with st.spinner("Checking the copy against each rule. This usually takes 15 to 35 seconds…", show_time=True):
        try:
            st.session_state["report"] = evaluate_ad(client, rule_set, ad_text)
            st.session_state["report_ad"] = ad_text
            st.switch_page("views/results.py")
        except (LLMError, InputError) as exc:
            st.error(f"Check failed: {exc}")
