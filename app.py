"""OPIc 단어·숙어 학습 앱: 기기 판별과 메뉴."""
import streamlit as st

from opic import auth, ui

mobile = ui.setup_device() == "mobile"
st.set_page_config(page_title="OPIc 학습", page_icon="📚",
                   layout="centered" if mobile else "wide")
ui.apply_style()

pages = [
    st.Page("views/quiz.py", title="퀴즈", default=True),
    st.Page("views/compose.py", title="작문"),
    st.Page("views/dashboard.py", title="현황"),
    st.Page("views/add.py", title="추가"),
    st.Page("views/manage.py", title="관리"),
]
# Navigation is declared even when locked, so a link to a page is not "not found".
# Only page.run() below executes a page.
locked = not auth.allowed()
page = st.navigation(pages, position="hidden" if mobile or locked else "sidebar")
auth.require_login()

storage = ui.get_storage()
if "refreshed" not in st.session_state:
    st.session_state.refreshed = True
    storage.refresh()

if mobile:
    choice = st.session_state.view_choice
    query = None if choice == "auto" else {"view": choice}
    with st.container(key="topnav", horizontal=True, wrap=False):
        for item in pages:
            st.page_link(item, label=item.title, query_params=query, width="stretch")
    with st.expander("화면 설정"):
        ui.view_selector()
    ui.show_sync_status(storage)
else:
    with st.sidebar:
        ui.view_selector()
        ui.show_sync_status(storage)

page.run()
