"""Password gate. The password comes from secrets and is never shown, logged or stored."""
import hashlib
import hmac
import time
from pathlib import Path

import streamlit as st
from streamlit import config

from . import ui

COOKIE = "opic_login"
COOKIE_SECONDS = 30 * 24 * 60 * 60
_LABEL = b"opic-study login v1"
_sleep = time.sleep  # replaced in tests


def _secrets_broken():
    """A secrets file is there but cannot be read."""
    return (not st.secrets.load_if_toml_exists()
            and any(Path(p).exists() for p in config.get_option("secrets.files")))


def _password():
    try:
        value = str(st.secrets["app"]["password"])
    except Exception:  # no secrets.toml, or no [app] password
        return ""
    return value if value.strip() else ""


def cookie_value(password):
    return hmac.new(password.encode("utf-8"), _LABEL, hashlib.sha256).hexdigest()


def _same(a, b):
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def _cookies():
    return st.context.cookies


def _submit(password):
    typed = st.session_state.login_password
    st.session_state.login_password = ""
    if _same(typed, password):
        st.session_state.auth = cookie_value(password)
        st.session_state.remember = st.session_state.login_remember
        st.session_state.pop("login_failed", None)
    else:
        _sleep(1)
        st.session_state.login_failed = True


def _write_cookie(value):
    st.html(f"""<script>
    document.cookie = "{COOKIE}={value}; Max-Age={COOKIE_SECONDS}; Path=/; SameSite=Lax"
      + (location.protocol === "https:" ? "; Secure" : "");
    </script>""", unsafe_allow_javascript=True)


def allowed():
    """Whether this session may see the app; draws nothing."""
    if _secrets_broken():
        return False
    password = _password()
    if not password:
        return ui.github_config() is None  # plain local use
    expected = cookie_value(password)
    if _same(st.session_state.get("auth", ""), expected):
        return True
    if _same(str(_cookies().get(COOKIE, "")), expected):
        st.session_state.auth = expected
        return True
    return False


def require_login():
    """Stop the run with the login screen unless this session may see the app."""
    if _secrets_broken():
        st.error("secrets.toml 파일을 읽을 수 없어요. 내용의 형식을 확인해 주세요.")
        st.stop()
    password = _password()
    if allowed():
        # Written on every run: an element from a single run could be replaced
        # before the browser has executed it.
        if password and st.session_state.get("remember"):
            _write_cookie(cookie_value(password))
        return
    if not password:
        st.error("비밀번호가 설정되지 않아 앱을 잠갔어요. "
                 "Secrets에 [app] password를 추가해 주세요.")
        st.code('[app]\npassword = "길고 다른 곳에서 쓰지 않는 비밀번호"', language="toml")
        st.stop()

    st.title("OPIc 학습", anchor=False)
    with st.form("login"):
        st.text_input("비밀번호", type="password", key="login_password",
                      autocomplete="current-password")
        st.checkbox("이 기기에서 로그인 유지", value=True, key="login_remember")
        st.form_submit_button("들어가기", type="primary", on_click=_submit, args=(password,),
                              width=ui.button_width())
    if st.session_state.get("login_failed"):
        st.error("비밀번호가 맞지 않아요.")
    st.stop()
