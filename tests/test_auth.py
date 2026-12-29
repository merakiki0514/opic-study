import pytest
from streamlit.testing.v1 import AppTest

from conftest import ROOT
from opic import auth, ui

PASSWORD = "correct horse 배터리"
TERMS = ("messy", "layout", "be close to", "지저분한", "office")


@pytest.fixture(autouse=True)
def waits(monkeypatch):
    calls = []
    monkeypatch.setattr(auth, "_sleep", calls.append)
    monkeypatch.setattr(auth, "_cookies", dict)
    return calls


def app(password=PASSWORD, github=None, page=None, view=None):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
    at.secrets["github"] = github or {}
    if password is not None:
        at.secrets["app"] = {"password": password}
    if view:
        at.query_params["view"] = view
    if page:
        at.switch_page(f"views/{page}.py")
    at.run()
    assert not at.exception
    return at


def login(at, password=PASSWORD, remember=True):
    at.text_input(key="login_password").input(password)
    at.checkbox(key="login_remember").set_value(remember)
    at.button[0].click().run()
    assert not at.exception
    return at


def logged_in(at):
    return not any(t.key == "login_password" for t in at.text_input)


def cookie_scripts(at):
    return [e.proto.body for e in at.get("html") if "document.cookie" in e.proto.body]


@pytest.fixture
def no_storage(monkeypatch):
    def forbidden():
        raise AssertionError("storage opened while locked")

    monkeypatch.setattr(ui, "get_storage", forbidden)


@pytest.mark.parametrize("page", [None, "quiz", "compose", "dashboard", "add", "manage"])
@pytest.mark.parametrize("view", ["pc", "mobile"])
def test_locked_run_shows_nothing(data_dir, no_storage, page, view):
    at = app(page=page, view=view)
    assert not logged_in(at) and at.query_params["view"] in (view, [view])
    assert [t.value for t in at.title] == ["OPIc 학습"]
    assert len(at.text_input) == 1 and len(at.button) == 1
    assert not (at.radio or at.metric or at.dataframe or at.caption or at.expander)
    text = shown(at)
    assert not any(term in text for term in TERMS)
    assert PASSWORD not in text


def test_term_search_would_notice_a_leak(data_dir):
    text = shown(app(password=None, page="manage", view="mobile"))
    assert all(term in text for term in ("messy", "be close to", "지저분한"))


def test_wrong_password(data_dir, no_storage, waits):
    at = login(app(), "wrong")
    assert not logged_in(at) and waits == [1]
    assert [e.value for e in at.error] == ["비밀번호가 맞지 않아요."]
    assert not cookie_scripts(at)


def test_right_password_sets_cookie_without_the_password(data_dir, waits):
    at = login(app())
    assert logged_in(at) and at.title[0].value == "랜덤 퀴즈" and not waits
    [script] = cookie_scripts(at)
    assert auth.cookie_value(PASSWORD) in script and PASSWORD not in script
    assert "Max-Age=2592000" in script and "SameSite=Lax" in script
    at.run()
    assert logged_in(at)


def test_unchecked_box_writes_no_cookie(data_dir):
    at = login(app(), remember=False)
    assert logged_in(at) and not cookie_scripts(at)


def test_deep_link_opens_requested_page_after_login(data_dir):
    at = app(page="dashboard", view="mobile")
    assert not logged_in(at)
    login(at)
    assert at.title[0].value == "기억률 현황" and at.query_params["view"] in ("mobile", ["mobile"])


def test_valid_and_stale_cookie(data_dir, monkeypatch):
    monkeypatch.setattr(auth, "_cookies",
                        lambda: {auth.COOKIE: auth.cookie_value(PASSWORD)})
    assert logged_in(app())
    assert not logged_in(app(password="changed password"))


def test_junk_cookie(data_dir, monkeypatch):
    monkeypatch.setattr(auth, "_cookies", lambda: {auth.COOKIE: "한글"})
    assert not logged_in(app())


def test_password_change_ends_a_running_session(data_dir):
    at = login(app())
    at.secrets["app"] = {"password": "changed password"}
    at.run()
    assert not logged_in(at)


@pytest.mark.parametrize("password", [None, "", "   "])
def test_github_mode_without_password_fails_closed(data_dir, no_storage, password):
    at = app(password=password, github={"token": "t", "repo": "me/opic"})
    assert "[app] password" in at.error[0].value
    assert not at.title and not at.text_input and not at.button and not at.radio


@pytest.mark.parametrize("password", [None, ""])
def test_plain_local_use_has_no_gate(data_dir, password):
    at = app(password=password)
    assert at.title[0].value == "랜덤 퀴즈" and not cookie_scripts(at)


def test_unreadable_secrets_file_fails_closed(data_dir, no_storage, tmp_path, monkeypatch):
    from streamlit import config
    from streamlit.runtime.secrets import Secrets
    import streamlit as st

    broken = tmp_path / "secrets.toml"
    broken.write_text("[app\npassword=", encoding="utf-8")
    original = config.get_option
    monkeypatch.setattr(config, "get_option",
                        lambda key: [str(broken)] if key == "secrets.files" else original(key))
    monkeypatch.setattr(st, "secrets", Secrets())
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    assert not at.exception and "secrets.toml" in at.error[0].value and not at.title


def shown(at):
    """Everything sent to the page, as text."""
    return "\n".join(str(e.proto) for block in (at.main, at.sidebar) for e in block
                     if getattr(e, "proto", None) is not None)
