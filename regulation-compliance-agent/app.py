"""Streamlit entry point. Run with:  streamlit run app.py

Navigation shell only. Pages live in ``views/``; all logic lives in ``regcheck``.
"""

import logging

import streamlit as st
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s %(message)s")
logging.getLogger("regcheck").setLevel(logging.INFO)

# Streamlit drops a widget's value when its page is not shown. Re-assigning it on every page
# keeps the user's copy while they read the results.
if "ad_text" in st.session_state:
    st.session_state["ad_text"] = st.session_state["ad_text"]

st.set_page_config(page_title="Regulation Compliance Agent (POC)", layout="wide", initial_sidebar_state="expanded")

pages = [
    st.Page("views/rules.py", title="1 · Rules", icon="📜", default=True),
    st.Page("views/check.py", title="2 · Check copy", icon="✍️"),
    st.Page("views/results.py", title="3 · Results", icon="🔎"),
    st.Page("views/how_it_works.py", title="How it works", icon="🧭"),
]
page = st.navigation(pages)
if st.session_state.get("current_page") != page.title:
    st.session_state["current_page"] = page.title
    st.session_state["table_ticks"] = {}  # see starting_ticks() in views/rules.py
page.run()
