import random
import uuid

import streamlit as st

from opic import compose, ui

storage = ui.get_storage()
items = ui.load_items(storage)
usable = {i: item for i, item in items.items()
          if compose.words(item["example_en"]) and item["example_ko"].strip()}


def new_question(level):
    previous = st.session_state.get("composing", {}).get("item_id")
    item_id = random.choice([i for i in usable if i != previous] or list(usable))
    sentence = usable[item_id]["example_en"]
    others = [item["example_en"] for i, item in items.items() if i != item_id]
    st.session_state.composing = {
        "id": uuid.uuid4().hex[:8], "item_id": item_id, "level": level, "sentence": sentence,
        "cards": compose.make_cards(sentence, level, others), "result": None,
    }


def handle(question, value):
    """Record a submission from the card component exactly once."""
    if not value or question["result"] is not None:
        return
    order = [i for i in value.get("order", [])
             if isinstance(i, int) and 0 <= i < len(question["cards"])]
    chosen = [question["cards"][i] for i in order]
    correct = compose.grade(chosen, question["sentence"])
    try:
        row = storage.add("reviews", {"item_id": question["item_id"], "mode": "compose",
                                      "correct": int(correct)})
    except OSError:
        st.error("기록을 저장하지 못했어요. reviews.csv가 열려 있으면 닫고 다시 눌러 주세요.")
        return
    question["result"] = {"correct": correct, "text": " ".join(chosen), "review_id": row["id"]}
    st.rerun()


def flip():
    result = st.session_state.composing["result"]
    try:
        storage.update("reviews", result["review_id"], {"correct": int(not result["correct"])})
    except OSError:
        st.session_state.compose_error = "기록을 고치지 못했어요. reviews.csv가 열려 있으면 닫아 주세요."
        return
    result["correct"] = not result["correct"]


st.title("카드 작문", anchor=False)
if not usable:
    st.info("영어 예문과 한글 예문이 모두 있는 항목이 없어요. '추가'나 '관리' 메뉴에서 예문을 넣어 주세요.")
    st.stop()

level = st.radio("난이도", [compose.EASY, compose.HARD], key="compose_level", horizontal=True)
question = st.session_state.get("composing")
if (question is None or question["level"] != level or question["item_id"] not in usable
        or usable[question["item_id"]]["example_en"] != question["sentence"]):
    new_question(level)
    question = st.session_state.composing

item = usable[question["item_id"]]
st.subheader(ui.esc(item["example_ko"]), anchor=False)
result = question["result"]
if result is None:
    st.caption("카드를 끌어다 놓거나 눌러서 영어 문장을 만들어 주세요."
               + (" 쓰지 않는 카드도 섞여 있어요." if level == compose.HARD else ""))
    handle(question, ui.cards(question["cards"], question["id"]))
    st.button("다른 문장", on_click=new_question, args=(level,), width=ui.button_width())
else:
    if "compose_error" in st.session_state:
        st.error(st.session_state.pop("compose_error"))
    if result["correct"]:
        st.success("정답이에요!")
    else:
        st.error("아쉬워요.")
    st.markdown(f"내 문장: {ui.esc(result['text'] or '(빈칸)')}")
    st.markdown(f"정답: **{ui.esc(question['sentence'])}**")
    st.markdown(f"{ui.esc(item['term'])} — {ui.esc(item['meaning'])}")
    st.button("다음 문장", type="primary", on_click=new_question, args=(level,),
              shortcut="Enter", key="next_sentence", width=ui.button_width())
    st.button("오답으로 바꾸기" if result["correct"] else "정답으로 바꾸기",
              on_click=flip, key="flip_compose", width=ui.button_width())
