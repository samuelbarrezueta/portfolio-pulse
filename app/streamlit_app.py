"""Portfolio Pulse web app (S5). Run locally with: streamlit run app/streamlit_app.py

Pages follow how a PMO works: portfolio overview -> programme -> risk, plus lessons search
and the steering brief. Visitors see code output and pre-generated AI examples for free;
live Claude calls need ANTHROPIC_API_KEY and APP_PASSWORD as secrets and the password typed
in the sidebar (at most 20 calls per session).
"""
from __future__ import annotations

import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
for path in (APP_DIR, APP_DIR.parent / "src"):  # works without `pip install -e .`
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import streamlit as st  # noqa: E402

import ui  # noqa: E402

st.set_page_config(page_title="Portfolio Pulse", page_icon="📈", layout="wide")
ui.export_api_key()

pages = st.navigation({
    "Portfolio": [
        st.Page(ui.PAGES["overview"], title="Overview", icon=":material/dashboard:", default=True),
        st.Page(ui.PAGES["programme"], title="Programmes", icon=":material/folder_open:"),
        st.Page(ui.PAGES["risks"], title="Risk register", icon=":material/warning:"),
        st.Page(ui.PAGES["meeting"], title="Steering meeting", icon=":material/groups:"),
    ],
    "AI assistant": [
        st.Page(ui.PAGES["lessons"], title="Ask the lessons", icon=":material/forum:"),
        st.Page(ui.PAGES["brief"], title="Steering brief", icon=":material/description:"),
    ],
})

with st.sidebar:
    st.markdown("### 📈 Portfolio Pulse")
    st.caption("Numbers by code. Words by AI. Every claim traced to a record.")
    st.caption(f"**Synthetic data.** Northwind Devices and everything in it is invented. "
               f"As of {ui.REFERENCE_DATE:%d %b %Y}.")
    with st.expander("Live AI", icon=":material/lock:",
                     expanded=bool(st.session_state.get("password"))):
        st.text_input("Password", type="password", key="password",
                      help="Without it you see pre-generated AI examples. Ask the author.")
        if ui.live_ai_ready():
            st.success(f"Live Claude on · {ui.calls_left()} calls left")
        elif st.session_state.get("password") and ui.call_budget().left() == 0:
            st.warning("Today's live AI budget is used up. Showing examples.")
        elif st.session_state.get("password"):
            st.warning("Wrong password, or no calls left.")
        else:
            st.caption("Showing pre-generated AI examples.")
    st.markdown("[Source code on GitHub](https://github.com/samuelbarrezueta/portfolio-pulse)")

pages.run()
