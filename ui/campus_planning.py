"""Local group availability and campus travel tools on the dashboard."""
from datetime import datetime, timedelta
from uuid import uuid4

import pandas as pd
import streamlit as st

from modules.campus_planning import (
    CAMPUSES, SLOT_FORMAT, VOTES, WALK_SPANS, estimated_walk, make_poll, next_course,
    plan_arrival, read_invitation, suggest_availability, tally_replies,
)
from modules.schedule_import import CAMPUS_TZ


def render_availability() -> None:
    with st.expander("我们什么时候都空"):
        st.caption("发邀约码，收回填码。每份回填只含本轮时段的选择与去重编号。")
        organizer, participant = st.tabs(["发起与汇总", "回填时段"])
        with organizer:
            _render_organizer()
        with participant:
            _render_participant()


def _render_organizer() -> None:
    tomorrow = datetime.now(CAMPUS_TZ).date() + timedelta(days=1)
    with st.form("availability_create"):
        name, length = st.columns([2, 1])
        title = name.text_input("活动名称", placeholder="物理实验小组碰头", max_chars=60)
        minutes = length.number_input("活动时长（分钟）", min_value=10, max_value=240, value=45, step=5)
        candidates = st.text_area("候选开始时间（北京时间）", max_chars=220,
                                  placeholder=f"{tomorrow} 14:30\n{tomorrow + timedelta(days=1)} 16:00")
        if st.form_submit_button("生成邀约码"):
            try:
                st.session_state["availability_poll"] = make_poll(title, minutes, candidates.splitlines())
                st.session_state.pop("availability_replies", None)
            except ValueError as exc:
                st.error(str(exc))

    poll = st.session_state.get("availability_poll")
    if poll is None:
        return
    st.code(poll.invitation(), language=None)
    replies = st.text_area("回填码（每行一个）", key="availability_replies", max_chars=32_000)
    total, counts, invalid = tally_replies(poll, [line.strip() for line in replies.splitlines() if line.strip()])
    if invalid:
        st.warning("这些行的回填码无效或不属于此邀约：" + "、".join(map(str, invalid)))
    st.caption(f"已收到 {total} 份回填。")
    rows = []
    for start, (yes, maybe, no) in zip(poll.starts, counts):
        rows.append({"候选时段": _slot_label(start, poll.minutes), "可来": yes, "待定": maybe, "不能来": no})
    st.dataframe(pd.DataFrame(rows).sort_values(["可来", "待定"], ascending=[False, True], kind="stable"),
                 hide_index=True, width="stretch")
    agreed = [_slot_label(t, poll.minutes) for t, (yes, _, _) in zip(poll.starts, counts) if total and yes == total]
    if agreed:
        st.success("已回填的人都能来 · " + "、".join(agreed))


def _render_participant() -> None:
    invitation = st.text_input("粘贴邀约码", max_chars=2048)
    if not invitation.strip():
        return
    try:
        poll = read_invitation(invitation)
    except ValueError as exc:
        st.warning(str(exc))
        return
    st.text(poll.title)
    suggestions = suggest_availability(poll)
    key = poll.invitation()
    with st.form(f"availability_vote_{key}"):
        votes = []
        for start, (suggested, reason) in zip(poll.starts, suggestions):
            votes.append(st.radio(_slot_label(start, poll.minutes), VOTES, index=VOTES.index(suggested), horizontal=True))
            st.caption(reason)
        if st.form_submit_button("生成回填码", type="primary"):
            participant = st.session_state.setdefault("availability_participant", uuid4().hex)
            st.session_state["availability_last_reply"] = (key, poll.reply(tuple(votes), participant))
    previous = st.session_state.get("availability_last_reply")
    if previous and previous[0] == key:
        st.code(previous[1], language=None)


def _slot_label(start: datetime, minutes: int) -> str:
    end = start + timedelta(minutes=minutes)
    end_label = end.strftime("%H:%M" if end.date() == start.date() else SLOT_FORMAT)
    return f"{start.strftime(SLOT_FORMAT)} – {end_label}"


def render_arrival_check() -> None:
    with st.expander("我现在赶得上吗"):
        now = datetime.now(CAMPUS_TZ).replace(second=0, microsecond=0)
        if st.checkbox("从现在出发", value=True):
            start = now
            st.caption(f"北京时间 {now.strftime(SLOT_FORMAT)}")
        else:
            first, second = st.columns(2)
            start = datetime.combine(first.date_input("出发日期", value=now.date(), key="arrival_start_date"),
                                     second.time_input("计划出发时间", value=now.time(), step=60,
                                                       key="arrival_start_time"), CAMPUS_TZ)
        course = next_course(start)
        deadline = _render_deadline(start, course)
        walk, description = _render_travel_time()
        left, right = st.columns(2)
        activity = left.number_input("办事时长（分钟）", min_value=0, max_value=360, value=20, step=5)
        buffer = right.number_input("排队 / 电梯 / 预留（分钟）", min_value=0, max_value=180, value=5)
        if st.button("看看赶不赶得上", type="primary"):
            try:
                plan = plan_arrival(start, deadline, walk, activity, buffer)
            except ValueError as exc:
                st.warning(str(exc))
                return
            {"按估算赶得上": st.success, "时间偏紧": st.warning, "按估算赶不上": st.error}[plan.status](plan.status)
            st.write(f"{description} {walk[0]}–{walk[1]} 分钟 · 预计完成 {plan.fastest_arrival.strftime(SLOT_FORMAT)}"
                     f" 至 {plan.conservative_arrival.strftime(SLOT_FORMAT)}")
            st.write(f"按估算上限最晚出发 **{plan.latest_departure.strftime(SLOT_FORMAT)}** · "
                     f"{'剩余' if plan.conservative_slack >= 0 else '还差'} **{abs(plan.conservative_slack)} 分钟**")


def _render_deadline(start: datetime, course: tuple[str, datetime] | None) -> datetime:
    if course:
        mode = st.radio("到达截止", ["下一节有具体时钟的课", "自选时间"], horizontal=True)
        if mode == "下一节有具体时钟的课":
            st.text(f"{course[0]} · {course[1].strftime(SLOT_FORMAT)}")
            return course[1]
    fallback = start + timedelta(hours=1)
    first, second = st.columns(2)
    return datetime.combine(first.date_input("到达日期", value=fallback.date(), key="arrival_deadline_date"),
                            second.time_input("最迟几点到", value=fallback.time(), step=60,
                                              key="arrival_deadline_time"), CAMPUS_TZ)


def _render_travel_time() -> tuple[tuple[int, int], str]:
    mode = st.radio("交通耗时", ["按校区面积估算校内步行", "填写实测或跨校区用时"], horizontal=True)
    if mode == "填写实测或跨校区用时":
        minutes = st.number_input("合计交通时间（分钟）", min_value=0, max_value=480, value=15)
        return (minutes, minutes), "所填交通"

    label = st.selectbox("校区", (*CAMPUSES, "自填校区面积"))
    if label in CAMPUSES:
        area, basis, link = CAMPUSES[label]
        st.caption(f"{basis} · 约 {area:.2f} 万平方米 · [面积来源]({link})")
    else:
        area = st.number_input("校区占地面积（万平方米）", min_value=0.1, max_value=1000.0, value=30.0, step=0.1)
    first, second, third = st.columns([1, 1, 1])
    span = first.selectbox("走多远", WALK_SPANS, index=1)
    trips = 2 if second.checkbox("估算往返") else 1
    speed = third.number_input("步速（米/分钟）", min_value=30, max_value=140, value=75, step=5)
    st.caption("步行区间按占地面积的平方根、活动范围和步速估算。楼栋路线、坡道与出入口请用实测时长校准。")
    return estimated_walk(area, span, speed, trips), "校内步行估算"
