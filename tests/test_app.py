import streamlit as st
from streamlit.testing.v1 import AppTest

from conftest import ROOT
from opic import compose, ui
from opic.storage import Storage


def app(page=None, view=None):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
    at.secrets["github"] = {}  # never pick up a real token from secrets.toml
    if view:
        at.query_params["view"] = view
    at.run()
    if page:
        at.switch_page(f"views/{page}.py").run()
    assert not at.exception
    return at


def click(at, label):
    next(b for b in at.button if b.label.startswith(label)).click().run()
    assert not at.exception


def reviews(data_dir):
    return Storage(data_dir).read("reviews")


def test_detect_device():
    assert ui.detect_device("Mozilla/5.0 (iPhone; CPU iPhone OS) Mobile/15E") == "mobile"
    assert ui.detect_device("Mozilla/5.0 (Windows NT 10.0)") == "pc"
    assert ui.detect_device(None) == "pc"


def test_every_page_in_both_views(data_dir):
    for view in ("pc", "mobile"):
        for page in ("quiz", "compose", "dashboard", "add", "manage"):
            at = app(page, view)
            assert at.title and at.query_params["view"] in (view, [view])


def test_full_quiz_round(data_dir):
    at = app()
    at.radio(key="quiz_direction").set_value("영어→뜻")
    at.radio(key="quiz_count").set_value(5)
    click(at, "시작하기")
    store = Storage(data_dir)
    meanings = {r["term"]: r["meaning"] for t in ("words", "idioms") for r in store.read(t)}
    for number in range(4):
        term = at.header[0].value.replace("\\", "")
        at.text_input[0].input("틀린답" if number == 0 else meanings[term].split(",")[0])
        click(at, "제출")
        assert len(reviews(data_dir)) == number + 1
        at.run()  # a rerun must not record again
        assert len(reviews(data_dir)) == number + 1
        if number == 1:
            click(at, "오답으로 바꾸기")
            assert len(reviews(data_dir)) == 2 and reviews(data_dir)[1]["correct"] == "0"
        click(at, "다음 문제" if number < 3 else "결과 보기")
    assert at.metric[0].value == "2 / 4"
    click(at, "틀린 것만")
    assert len(at.session_state.quiz["questions"]) == 2


def test_quiz_settings_are_remembered(data_dir):
    def chosen(at):
        return [at.radio(key=f"quiz_{n}").value for n in ("direction", "scope", "count")]

    at = app()
    assert chosen(at) == ["영어→뜻", "all", 10]
    at.radio(key="quiz_direction").set_value("뜻→영어")
    at.radio(key="quiz_scope").set_value("words")
    at.radio(key="quiz_count").set_value(5)
    at.run()
    at.switch_page("views/add.py").run()
    at.switch_page("views/quiz.py").run()
    assert chosen(at) == ["뜻→영어", "words", 5]
    click(at, "시작하기")
    click(at, "그만하기")
    assert chosen(at) == ["뜻→영어", "words", 5]


def test_quiz_survives_deleted_items(data_dir):
    at = app()
    click(at, "시작하기")
    store = Storage(data_dir)
    for item_id, _ in at.session_state.quiz["questions"][:2]:
        store.delete("words" if item_id[0] == "w" else "idioms", item_id)
    at.run()
    assert not at.exception and at.session_state.quiz["index"] == 2
    for table in ("words", "idioms"):
        for row in store.read(table):
            store.delete(table, row["id"])
    at.run()
    assert not at.exception


def test_ko2en_without_example_before_answer(data_dir):
    at = app()
    at.radio(key="quiz_direction").set_value("뜻→영어")
    at.radio(key="quiz_scope").set_value("idioms")
    click(at, "시작하기")
    shown = " ".join(m.value for m in at.markdown)
    assert "office" not in shown and "station" not in shown
    click(at, "제출")
    assert reviews(data_dir)[0]["correct"] == "0" and reviews(data_dir)[0]["mode"] == "ko2en"


def test_compose_records_once(data_dir, monkeypatch):
    def solve(texts, question_id):
        item_id = st.session_state.composing["item_id"]
        sentence = st.session_state.composing["sentence"]
        assert item_id and sentence
        left, order = compose.words(sentence), []
        while left:
            for index, text in enumerate(texts):
                parts = text.split()
                if index not in order and left[:len(parts)] == parts:
                    order.append(index)
                    left = left[len(parts):]
                    break
        return {"order": order, "nonce": "n"}

    monkeypatch.setattr(ui, "cards", solve)
    at = app("compose")
    assert [s.value for s in at.success] == ["정답이에요!"]
    at.run()
    assert len(reviews(data_dir)) == 1
    assert reviews(data_dir)[0]["mode"] == "compose" and reviews(data_dir)[0]["correct"] == "1"
    first = reviews(data_dir)[0]["id"]
    click(at, "오답으로 바꾸기")
    assert [(r["id"], r["correct"]) for r in reviews(data_dir)] == [(first, "0")]
    click(at, "정답으로 바꾸기")
    assert [(r["id"], r["correct"]) for r in reviews(data_dir)] == [(first, "1")]
    click(at, "다음 문장")
    assert len(reviews(data_dir)) == 2


def test_dashboard_empty_and_filled(data_dir):
    at = app("dashboard")
    assert at.metric[0].value == "0%" and at.info
    store = Storage(data_dir)
    store.add("reviews", {"item_id": "w1", "mode": "en2ko", "correct": 0})
    store.add("reviews", {"item_id": "gone", "mode": "en2ko", "correct": 1})
    at = app("dashboard")
    assert next(m for m in at.metric if m.label == "오늘 푼 문제").value == "1문제"
    assert len(at.dataframe) == 1
    for name in ("words", "idioms"):
        (data_dir / f"{name}.csv").unlink()
    assert app("dashboard").info


def test_add(data_dir):
    at = app("add")
    at.text_input(key="add_term_0").input("MESSY")
    at.text_input(key="add_meaning_0").input("x")
    click(at, "저장")
    assert at.warning and at.text_input(key="add_term_0").value == "MESSY"
    at.text_input(key="add_term_0").input("tidy")
    at.text_input(key="add_meaning_0").input("")
    click(at, "저장")
    assert at.error and at.text_input(key="add_term_0").value == "tidy"
    at.text_input(key="add_meaning_0").input("깔끔한")
    click(at, "저장")
    assert at.success and at.text_input(key="add_term_1").value == ""
    assert Storage(data_dir).read("words")[-1]["term"] == "tidy"


def test_manage_search_edit_delete_pc(data_dir):
    at = app("manage", "pc")
    at.text_input(key="search").input("messy").run()
    assert len(at.dataframe[0].value) == 1
    at.selectbox(key="selected").select("w1").run()
    at.text_input(key="edit_meaning_w1").input("어질러진")
    click(at, "수정 저장")
    assert Storage(data_dir).read("words")[0]["meaning"] == "어질러진"
    click(at, "삭제")
    assert len(Storage(data_dir).read("words")) == 2
    click(at, "삭제 확인")
    assert [r["id"] for r in Storage(data_dir).read("words")] == ["w2"]


def test_manage_mobile_cards(data_dir):
    at = app("manage", "mobile")
    assert not at.dataframe
    at.button(key="edit_w2").click().run()
    at.text_input(key="edit_term_w2").input("messy")
    click(at, "수정 저장")
    assert at.error
    at.button(key="del_w1").click().run()
    at.button(key="no_w1").click().run()
    at.button(key="del_w1").click().run()
    at.button(key="yes_w1").click().run()
    assert not at.exception
    assert [r["id"] for r in Storage(data_dir).read("words")] == ["w2"]
