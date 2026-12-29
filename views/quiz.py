import random
import uuid

import streamlit as st

from opic import grading, memory, ui

DIRECTIONS = ["영어→뜻", "뜻→영어", "섞어서"]
SCOPES = {"all": "전체", "words": "단어", "idioms": "숙어"}

storage = ui.get_storage()
items = ui.load_items(storage)


def new_set(questions):
    st.session_state.quiz = {"id": uuid.uuid4().hex[:8], "questions": questions,
                             "index": 0, "results": {}}


def start():
    scope = st.session_state.quiz_scope
    ids = [i for i, item in items.items() if scope in ("all", item["table"])]
    stats = memory.all_stats(ids, storage.read("reviews"), memory.now_kst())
    chosen = memory.weighted_sample(ids, stats, st.session_state.quiz_count)
    fixed = {"영어→뜻": "en2ko", "뜻→영어": "ko2en"}.get(st.session_state.quiz_direction)
    modes = [fixed or random.choice(("en2ko", "ko2en")) for _ in chosen]
    new_set(list(zip(chosen, modes)))


def submit(index, key):
    quiz = st.session_state.quiz
    if index != quiz["index"] or index in quiz["results"]:
        return
    item_id, mode = quiz["questions"][index]
    item = items.get(item_id)
    if item is None:
        return
    answer = st.session_state.get(key, "")
    if mode == "en2ko":
        verdict = grading.grade_meaning(answer, item["meaning"])
    else:
        verdict = grading.grade_term(answer, item, list(items.values()))
    try:
        row = storage.add("reviews", {"item_id": item_id, "mode": mode,
                                      "correct": int(verdict.correct)})
    except OSError:
        quiz["error"] = "기록을 저장하지 못했어요. reviews.csv가 열려 있으면 닫고 다시 제출해 주세요."
        return
    quiz["results"][index] = {"review_id": row["id"], "correct": verdict.correct,
                              "hint": verdict.hint, "answer": answer}


def flip(index):
    quiz = st.session_state.quiz
    result = quiz["results"][index]
    try:
        storage.update("reviews", result["review_id"], {"correct": int(not result["correct"])})
    except OSError:
        quiz["error"] = "기록을 고치지 못했어요. reviews.csv가 열려 있으면 닫아 주세요."
        return
    result["correct"] = not result["correct"]


def advance(index):
    quiz = st.session_state.quiz
    if quiz["index"] == index:  # a repeated Enter must not skip a question
        quiz["index"] += 1


def close():
    st.session_state.pop("quiz", None)


def remembered_radio(label, options, key, default, **kwargs):
    """Streamlit drops widget state when the widget is not shown, so keep a copy."""
    saved = f"saved_{key}"
    st.session_state[key] = st.session_state.get(key, st.session_state.get(saved, default))

    def keep():
        st.session_state[saved] = st.session_state[key]

    st.radio(label, options, key=key, on_change=keep, horizontal=True, **kwargs)


def show_setup():
    if not items:
        st.info("아직 저장된 단어가 없어요. '추가' 메뉴에서 먼저 넣어 주세요.")
        return
    remembered_radio("출제 방향", DIRECTIONS, "quiz_direction", DIRECTIONS[0])
    remembered_radio("범위", list(SCOPES), "quiz_scope", "all", format_func=SCOPES.get)
    remembered_radio("문제 수", [5, 10, 20], "quiz_count", 10)
    scope = st.session_state.quiz_scope
    empty = not any(scope in ("all", item["table"]) for item in items.values())
    if empty:
        st.info("이 범위에는 저장된 항목이 없어요.")
    st.button("시작하기", type="primary", on_click=start, disabled=empty,
              width=ui.button_width())


def show_question(quiz):
    index, total = quiz["index"], len(quiz["questions"])
    item_id, mode = quiz["questions"][index]
    item = items[item_id]
    st.progress(index / total, text=f"{index + 1} / {total}")
    st.caption(f"{ui.KINDS[item['table']]} · " + ("영어→뜻" if mode == "en2ko" else "뜻→영어"))
    st.header(ui.esc(item["term"] if mode == "en2ko" else item["meaning"]), anchor=False)
    result = quiz["results"].get(index)
    if result is None:
        key = f"answer_{quiz['id']}_{index}"
        with st.form(f"form_{quiz['id']}_{index}"):
            st.text_input("뜻을 써 주세요" if mode == "en2ko" else "영어로 써 주세요",
                          key=key, autocomplete="off")
            st.form_submit_button("제출", type="primary", on_click=submit,
                                  args=(index, key), width=ui.button_width())
        ui.focus_input(key)
        return

    if result["correct"]:
        st.success("정답이에요!")
    else:
        st.error("오답이에요." + (f" {result['hint']}" if result["hint"] else ""))
    st.markdown(f"내 답: {ui.esc(result['answer'] or '(빈칸)')}")
    st.markdown(f"**{ui.esc(item['term'])}** — {ui.esc(item['meaning'])}")
    for example in (item["example_en"], item["example_ko"]):
        if example:
            st.markdown(f"> {ui.esc(example)}")
    st.button("다음 문제" if index + 1 < total else "결과 보기",
              type="primary", on_click=advance, args=(index,), shortcut="Enter",
              key="next_question", width=ui.button_width())
    st.button("오답으로 바꾸기" if result["correct"] else "정답으로 바꾸기",
              on_click=flip, args=(index,), key="flip", width=ui.button_width())


def show_summary(quiz):
    results = quiz["results"]
    right = sum(r["correct"] for r in results.values())
    st.subheader("세트 결과", anchor=False)
    st.metric("점수", f"{right} / {len(results)}")
    wrong = [quiz["questions"][i] for i, r in sorted(results.items())
             if not r["correct"] and quiz["questions"][i][0] in items]
    if wrong:
        st.markdown("**틀린 항목**")
        for item_id, _ in wrong:
            item = items[item_id]
            st.markdown(f"- {ui.esc(item['term'])} — {ui.esc(item['meaning'])}")
        st.button("틀린 것만 다시 풀기", type="primary", on_click=new_set, args=(wrong,),
                  width=ui.button_width())
    elif results:
        st.success("모두 맞혔어요!")
    st.button("새 세트 만들기", on_click=close, width=ui.button_width())


st.title("랜덤 퀴즈", anchor=False)
quiz = st.session_state.get("quiz")
if quiz is None:
    show_setup()
else:
    if "error" in quiz:
        st.error(quiz.pop("error"))
    # Items deleted while the set was running are skipped.
    while quiz["index"] < len(quiz["questions"]) and quiz["questions"][quiz["index"]][0] not in items:
        quiz["index"] += 1
    if quiz["index"] < len(quiz["questions"]):
        show_question(quiz)
        st.button("그만하기", on_click=close, width=ui.button_width())
    else:
        show_summary(quiz)
