import pandas as pd
import streamlit as st

from opic import memory, ui

PAGE_SIZE = 10
FIELDS = {"term": "표현", "meaning": "뜻", "example_en": "영어 예문", "example_ko": "한글 예문"}

storage = ui.get_storage()
items = ui.load_items(storage)


def ask_delete(item_id):
    st.session_state.confirm_delete = item_id


def cancel():
    st.session_state.pop("confirm_delete", None)
    st.session_state.pop("editing", None)


def delete(item_id):
    item = items.get(item_id)
    cancel()
    if item is None:
        return
    try:
        storage.delete(item["table"], item_id)
    except OSError:
        st.session_state.manage_error = "삭제하지 못했어요. CSV 파일이 열려 있으면 닫아 주세요."
        return
    st.session_state.manage_flash = f"삭제했어요: {ui.esc(item['term'])}"


def edit(item_id):
    st.session_state.editing = item_id


def save(item_id):
    item = items.get(item_id)
    if item is None:
        return
    values = {f: st.session_state[f"edit_{f}_{item_id}"].strip() for f in FIELDS}
    values["term"] = " ".join(values["term"].split())
    if not values["term"] or not values["meaning"]:
        st.session_state.manage_error = "표현과 뜻은 꼭 입력해 주세요."
        return
    if any(r["id"] != item_id and " ".join(r["term"].split()).casefold() == values["term"].casefold()
           for r in storage.read(item["table"])):
        st.session_state.manage_error = "같은 표현이 이미 있어요."
        return
    try:
        storage.update(item["table"], item_id, values)
    except OSError:
        st.session_state.manage_error = "저장하지 못했어요. CSV 파일이 열려 있으면 닫아 주세요."
        return
    cancel()
    st.session_state.manage_flash = "수정했어요."


def edit_form(item):
    with st.form(f"edit_form_{item['id']}"):
        for name, label in FIELDS.items():
            st.text_input(label, item[name], key=f"edit_{name}_{item['id']}", autocomplete="off")
        st.form_submit_button("수정 저장", type="primary", on_click=save, args=(item["id"],),
                              width=ui.button_width())


def actions(item):
    item_id = item["id"]
    if st.session_state.get("confirm_delete") == item_id:
        st.warning(f"'{ui.esc(item['term'])}' 항목을 정말 삭제할까요? 되돌릴 수 없어요.")
        st.button("삭제 확인", type="primary", on_click=delete, args=(item_id,),
                  key=f"yes_{item_id}", width=ui.button_width())
        st.button("취소", on_click=cancel, key=f"no_{item_id}", width=ui.button_width())
    else:
        st.button("삭제", on_click=ask_delete, args=(item_id,), key=f"del_{item_id}",
                  width=ui.button_width())


st.title("저장한 항목 관리", anchor=False)
if "manage_flash" in st.session_state:
    st.success(st.session_state.pop("manage_flash"))
if "manage_error" in st.session_state:
    st.error(st.session_state.pop("manage_error"))

search = st.text_input("검색 (표현·뜻·예문)", key="search", autocomplete="off").strip().casefold()
scope = st.radio("종류", ["all", *ui.KINDS], format_func=lambda k: ui.KINDS.get(k, "전체"),
                 key="manage_kind", horizontal=True)
found = [item for item in items.values()
         if scope in ("all", item["table"])
         and (not search or any(search in item[f].casefold() for f in FIELDS))]
st.caption(f"{len(found)}개")
if not found:
    st.info("조건에 맞는 항목이 없어요.")
    st.stop()

stats = memory.all_stats(items, storage.read("reviews"), memory.now_kst())

if not ui.is_mobile():
    st.dataframe(pd.DataFrame([
        {"종류": ui.KINDS[i["table"]], **{label: i[f] for f, label in FIELDS.items()},
         "기억률(%)": round(stats[i["id"]].rate), "상태": stats[i["id"]].status} for i in found
    ]), hide_index=True, width="stretch")
    ids = [i["id"] for i in found]
    if st.session_state.get("selected") not in ids:
        st.session_state.pop("selected", None)
    chosen = st.selectbox("수정하거나 삭제할 항목", ids, index=None, key="selected",
                          format_func=lambda i: f"{items[i]['term']} — {items[i]['meaning']}",
                          placeholder="항목을 골라 주세요")
    if chosen:
        edit_form(items[chosen])
        actions(items[chosen])
else:
    pages = (len(found) - 1) // PAGE_SIZE + 1
    page = min(st.session_state.get("manage_page", 0), pages - 1)
    for item in found[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]:
        with st.container(border=True):
            st.markdown(f"**{ui.esc(item['term'])}** · {ui.KINDS[item['table']]}")
            st.markdown(ui.esc(item["meaning"]))
            st.caption(f"{stats[item['id']].status} · 기억률 {stats[item['id']].rate:.0f}%")
            if st.session_state.get("editing") == item["id"]:
                edit_form(item)
                st.button("수정 취소", on_click=cancel, key=f"close_{item['id']}",
                          width="stretch")
            else:
                st.button("수정", on_click=edit, args=(item["id"],), key=f"edit_{item['id']}",
                          width="stretch")
                actions(item)

    def go(number):
        st.session_state.manage_page = number

    if pages > 1:
        st.caption(f"{page + 1} / {pages} 쪽")
        st.button("이전", on_click=go, args=(page - 1,), disabled=page == 0, width="stretch")
        st.button("다음", on_click=go, args=(page + 1,), disabled=page == pages - 1,
                  width="stretch")
