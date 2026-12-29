import streamlit as st

from opic import ui

storage = ui.get_storage()
st.title("단어·숙어 추가", anchor=False)
if "add_flash" in st.session_state:
    st.success(st.session_state.pop("add_flash"))

# A new number gives empty widgets; after a failed check the number stays, keeping the input.
number = st.session_state.setdefault("add_number", 0)
table = st.radio("종류", list(ui.KINDS), format_func=ui.KINDS.get, key="add_kind",
                 horizontal=True)
with st.form(f"add_form_{number}"):
    term = st.text_input("표현 (필수)", key=f"add_term_{number}", autocomplete="off")
    meaning = st.text_input("뜻 (필수, 여러 뜻은 쉼표로)", key=f"add_meaning_{number}",
                            autocomplete="off")
    example_en = st.text_input("영어 예문 (선택)", key=f"add_en_{number}", autocomplete="off")
    example_ko = st.text_input("한글 예문 (선택)", key=f"add_ko_{number}", autocomplete="off")
    submitted = st.form_submit_button("저장", type="primary", width=ui.button_width())

if submitted:
    values = {"term": " ".join(term.split()), "meaning": meaning.strip(),
              "example_en": example_en.strip(), "example_ko": example_ko.strip()}
    existing = next((r for r in storage.read(table)
                     if " ".join(r["term"].split()).casefold() == values["term"].casefold()), None)
    if not values["term"] or not values["meaning"]:
        st.error("표현과 뜻은 꼭 입력해 주세요.")
    elif existing:
        st.warning(f"이미 있어요: {ui.esc(existing['term'])} — {ui.esc(existing['meaning'])}")
    else:
        try:
            storage.add(table, values)
        except OSError:
            st.error("저장하지 못했어요. CSV 파일이 열려 있으면 닫고 다시 저장해 주세요.")
        else:
            st.session_state.add_flash = f"저장했어요: {ui.esc(values['term'])}"
            st.session_state.add_number += 1
            st.rerun()
