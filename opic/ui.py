"""Device detection, shared styles and the storage connection."""
import html
import re
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from .storage import GitHubConfig, Storage, default_data_dir

VIEWS = {"auto": "자동", "pc": "PC", "mobile": "폰"}
KINDS = {"words": "단어", "idioms": "숙어"}

_cards = components.declare_component(
    "opic_cards", path=str(Path(__file__).parent / "components" / "cards"))


def github_config():
    try:
        section = dict(st.secrets["github"])
    except Exception:  # no secrets.toml, or no [github] section
        return None
    token = str(section.get("token", "")).strip()
    repo = str(section.get("repo", "")).strip()
    if not token or "/" not in repo:
        return None
    return GitHubConfig(token, repo, str(section.get("branch", "")).strip() or "data")


@st.cache_resource(show_spinner="데이터를 불러오는 중이에요...")
def _open_storage(data_dir, config):
    storage = Storage(data_dir, config)
    storage.start()
    return storage


def get_storage():
    return _open_storage(str(default_data_dir()), github_config())


def load_items(storage):
    """All words and idioms by id, each row tagged with its table."""
    return {row["id"]: {**row, "table": table}
            for table in KINDS for row in storage.read(table)}


# ----- device -----

def detect_device(user_agent):
    return "mobile" if re.search(r"Mobi|iPhone|iPod", user_agent or "") else "pc"


def setup_device():
    if "view_choice" not in st.session_state:
        requested = st.query_params.get("view")
        st.session_state.view_choice = requested if requested in ("pc", "mobile") else "auto"
    choice = st.session_state.view_choice
    # Page changes drop query params, so write it back on every run.
    if choice == "auto":
        st.query_params.pop("view", None)
    elif st.query_params.get("view") != choice:
        st.query_params["view"] = choice
    agent = st.context.headers.get("User-Agent", "")
    st.session_state.device = detect_device(agent) if choice == "auto" else choice
    return st.session_state.device


def is_mobile():
    return st.session_state.get("device") == "mobile"


def button_width():
    return "stretch" if is_mobile() else "content"


def view_selector():
    def apply():
        st.session_state.view_choice = st.session_state.view_widget or "auto"

    st.session_state.view_widget = st.session_state.view_choice
    st.radio("화면 모드", list(VIEWS), format_func=VIEWS.get, key="view_widget",
             horizontal=True, on_change=apply)


# ----- styles and helpers -----

def apply_style():
    # Set here, not in config.toml: a [theme] section there stops Streamlit following
    # the device's light/dark setting.
    css = """
    html { font-size: 17px; }
    .stButton button, .stFormSubmitButton button { min-height: 2.75rem; }
    """
    if is_mobile():
        css += """
        header[data-testid="stHeader"], [data-testid="stSidebar"],
        [data-testid="stSidebarCollapsedControl"] { display: none; }
        .block-container { padding: 0.5rem 0.75rem 5rem; }
        .block-container h1 { font-size: 1.6rem; padding: 0.25rem 0; }
        .block-container h2 { font-size: 1.6rem; padding: 0.25rem 0; }
        .block-container h3 { font-size: 1.25rem; }
        [data-testid="stMetric"] { padding: 0.4rem 0.75rem; }
        [data-testid="stMetric"] > div { padding: 0; }
        .stElementContainer:has(> [data-testid="stMetric"]) { flex: 1 1 0; min-width: 0; }
        [data-testid="stMetricValue"] { font-size: 1.5rem; }
        .stButton button, .stFormSubmitButton button { min-height: 48px; width: 100%; }
        [data-testid="stLayoutWrapper"]:has(> .st-key-topnav) {
            position: sticky; top: 0; z-index: 999; background: var(--opic-bg, Canvas);
            border-bottom: 1px solid rgba(128,128,128,.4); padding: 0.25rem 0; }
        .st-key-topnav { flex-wrap: nowrap; gap: 0.25rem; }
        .st-key-topnav > div { flex: 1 1 0; min-width: 0; }
        .st-key-topnav a { justify-content: center; min-height: 44px; padding: 0.25rem;
            width: 100%; border: 1px solid rgba(128,128,128,.4); border-radius: .5rem; }
        """
    st.html(f"<style>{css}</style>")
    if is_mobile():
        # The sticky menu needs the real theme background, which CSS cannot inherit here.
        st.html("""<script>
        window.opicBg ??= setInterval(() => {
          const app = document.querySelector(".stApp");
          if (app) document.documentElement.style.setProperty(
            "--opic-bg", getComputedStyle(app).backgroundColor);
        }, 300);
        </script>""", unsafe_allow_javascript=True)


def esc(text):
    """Keep "~", "*" and friends from being read as Markdown."""
    return re.sub(r"([\\`*_{}\[\]<>()#+\-.!|~$:])", r"\\\1", str(text))


def focus_input(widget_key):
    """Focus a text input and turn off phone keyboard auto-correction."""
    selector = html.escape(f".st-key-{widget_key} input", quote=False)
    st.html(f"""<script>
    (() => {{
      let tries = 0;
      const timer = setInterval(() => {{
        const input = document.querySelector("{selector}");
        if (input) {{
          input.setAttribute("autocapitalize", "off");
          input.setAttribute("autocorrect", "off");
          input.setAttribute("spellcheck", "false");
          input.focus();
        }}
        if (input || ++tries > 40) clearInterval(timer);
      }}, 50);
    }})();
    </script>""", unsafe_allow_javascript=True)


def cards(texts, question_id):
    """Drag-and-drop cards. Returns None or {"order": [card index], "nonce": str}."""
    return _cards(cards=texts, qid=question_id, key=f"cards_{question_id}", default=None)


def sync_status(storage):
    state, message = storage.status()
    if state == "error":
        st.error(f"저장 실패: {message} 데이터는 이 기기에 남아 있어요.")
        if st.button("다시 시도", key="retry_sync", width=button_width()):
            storage.retry()
            st.rerun()
    else:
        st.caption({"off": "💾 ", "pending": "⏳ ", "synced": "✅ "}[state] + message)


def show_sync_status(storage):
    run_every = None if storage.status()[0] == "off" else 5
    st.fragment(sync_status, run_every=run_every)(storage)
