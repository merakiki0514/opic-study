import altair as alt
import pandas as pd
import streamlit as st

from opic import memory, ui

storage = ui.get_storage()
items = ui.load_items(storage)
reviews = storage.read("reviews")
now = memory.now_kst()
stats = memory.all_stats(items, reviews, now)

st.title("기억률 현황", anchor=False)
if not items:
    st.info("아직 저장된 단어가 없어요. '추가' 메뉴에서 먼저 넣어 주세요.")
    st.stop()


def percent(ids):
    return f"{memory.average_rate(stats, ids):.0f}%" if ids else "-"


def row(values):
    """One row of metrics on PC, two per row on the phone."""
    if not ui.is_mobile():
        for box, (label, value) in zip(st.columns(len(values)), values):
            box.metric(label, value, border=True)
        return
    for start in range(0, len(values), 2):
        # st.columns would stack on a narrow screen.
        with st.container(horizontal=True, wrap=False):
            for label, value in values[start:start + 2]:
                st.metric(label, value, border=True, width="stretch")


row([("전체 기억률", percent(list(items)))] + [
    (f"{name} 기억률", percent([i for i in items if items[i]["table"] == table]))
    for table, name in ui.KINDS.items()])

st.subheader("상태별 개수", anchor=False)
# No unit in the value: four boxes are too narrow for "109개" on a small PC window.
row([(status, sum(s.status == status for s in stats.values()))
     for status in memory.STATUSES])

daily = memory.daily_counts(items, reviews, now)
right, total = memory.compose_accuracy(items, reviews)
accuracy = f"{100 * right / total:.0f}%" if total else "기록 없음"
if total and not ui.is_mobile():
    accuracy += f" ({right}/{total})"
row([("오늘 푼 문제", f"{daily[-1][1]}문제"), ("작문 정답률", accuracy)])
if total and ui.is_mobile():
    st.caption(f"작문 {total}번 중 {right}번 정답")

st.subheader("최근 14일 학습량", anchor=False)
if any(count for _, count in daily):
    frame = pd.DataFrame({"날짜": [f"{d.month}/{d.day}" for d, _ in daily],
                          "문제 수": [c for _, c in daily]})
    chart = alt.Chart(frame).mark_bar(color="#2a78d6", cornerRadiusEnd=4).encode(
        x=alt.X("날짜:N", sort=None, title=None, axis=alt.Axis(labelAngle=-45)),
        y=alt.Y("문제 수:Q", title=None, axis=alt.Axis(tickMinStep=1)),
        tooltip=["날짜", "문제 수"])
    st.altair_chart(chart, width="stretch")
else:
    st.info("최근 14일 동안 푼 퀴즈가 없어요.")

st.subheader("취약 항목", anchor=False)
weak = sorted((i for i in items if stats[i].status == memory.REVIEW),
              key=lambda i: stats[i].rate)[:15]
if not weak:
    st.info("복습이 필요한 항목이 없어요." if any(s.count for s in stats.values())
            else "퀴즈를 풀면 약한 항목이 여기에 보여요.")
elif ui.is_mobile():
    for item_id in weak:
        with st.container(border=True):
            st.markdown(f"**{ui.esc(items[item_id]['term'])}** · {stats[item_id].rate:.0f}%")
            st.markdown(ui.esc(items[item_id]["meaning"]))
else:
    st.dataframe(pd.DataFrame([
        {"표현": items[i]["term"], "뜻": items[i]["meaning"],
         "기억률(%)": round(stats[i].rate), "푼 횟수": stats[i].count} for i in weak
    ]), hide_index=True, width="stretch")
