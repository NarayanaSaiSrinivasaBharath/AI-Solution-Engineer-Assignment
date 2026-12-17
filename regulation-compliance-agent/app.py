"""Streamlit entry point. Run with:  streamlit run app.py

Navigation shell only. Pages live in ``views/``; all logic lives in ``regcheck``.
"""

import streamlit as st
from dotenv import load_dotenv

load_dotenv()
st.set_page_config(page_title="Regulation Compliance Agent (POC)", layout="wide", initial_sidebar_state="expanded")

pages = [
    st.Page("views/rules.py", title="1 · Rules", icon="📜", default=True),
    st.Page("views/check.py", title="2 · Check copy", icon="✍️"),
    st.Page("views/results.py", title="3 · Results", icon="🔎"),
    st.Page("views/how_it_works.py", title="How it works", icon="🧭"),
]
st.navigation(pages).run()
