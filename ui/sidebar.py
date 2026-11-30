from __future__ import annotations

import html as html_mod
import os
from datetime import datetime
from functools import partial

import streamlit as st

from config import APP_NAME
from modules.mock_data import (
    get_finance,
    get_health,
    get_today_schedule,
    get_todos,
    get_upcoming_exams,
)
from modules.persistence import (
    add_expense,
    increment_water,
    log_exercise,
    log_mood,
    log_sleep,
    set_budget,
    set_exercise_goal,
    update_todo_status,
)
from modules.finance import EXPENSE_CATEGORIES, INCOME
from ui.chat import clear_general_chat
from ui.components import ICON_CAP, render_saved_checkbox, toast_and_rerun
from ui.model_settings import active_chat_settings
from modules.schedule import campus_today

_MOOD_OPTIONS = ["😊 开心", "🙂 还行", "😐 一般", "😢 难过", "😫 疲惫"]
_WEEKDAY_MAP = {0: "周一", 1: "周二", 2: "周三", 3: "周四", 4: "周五", 5: "周六", 6: "周日"}
_PRIORITY_GRAY = {"🔴": "🔘", "🟡": "🔘", "🟢": "🔘"}


def _api_status() -> None:
    if active_chat_settings().api_key:
        st.caption("AI 模型已配置")
    else:
        st.caption("可在「AI 对话 → 模型 API 设置」添加模型。")


def _today_schedule_block() -> None:
    today_courses = get_today_schedule()
    today_wd = _WEEKDAY_MAP[campus_today().weekday()]
    st.markdown(f"### 今日课程（{today_wd}）")
    if today_courses:
        for course in today_courses:
            badge = "🧪" if course.get("type") == "实验" else "📖"
            st.markdown(
                f"{badge} **{course['course']}**  \n"
                f"⏰ {course['time']}  📍 {course['location']}"
            )
    else:
        st.caption("今日课表暂无课程。")


def _finance_block() -> None:
    finance = get_finance()
    st.markdown("### 财务快览")
    if finance["demo"]:
        st.caption("演示模式 · 含示例流水")

    st.metric(
        label="本月剩余预算" if finance["remaining"] is not None else "本月支出",
        value=f"¥{(finance['remaining'] if finance['remaining'] is not None else finance['spent']):,.2f}",
        delta=f"收入 ¥{finance['income']:,.2f} · 支出 ¥{finance['spent']:,.2f}",
        delta_color="off",
        border=True,
    )
    if finance["monthly_budget"] is not None:
        st.progress(min(finance["budget_usage_pct"] / 100, 1.0), text=f"预算使用 {finance['budget_usage_pct']:g}%")
        if finance["remaining"] < 0:
            st.warning(f"本月已超预算 ¥{-finance['remaining']:,.2f}。")
        else:
            st.caption(f"余下 {finance['days_left_in_month']} 天（含今天），按月预算平均每日余量 ¥{finance['suggested_daily']:.2f}")
    else:
        st.caption("可在「财务账本」设置本月和分类预算。")

    with st.expander("📋 最近收支流水"):
        if not finance["recent_transactions"]:
            st.caption("本月还没有流水。")
        for transaction in finance["recent_transactions"][:8]:
            icon = transaction.get("icon", "💳")
            safe_item = html_mod.escape(transaction["item"])
            safe_cat = html_mod.escape(transaction["category"])
            st.markdown(
                f"{icon} <strong>{safe_item}</strong> · {'+' if transaction['kind'] == INCOME else '−'}¥{transaction['amount']:.2f}  "
                f"<br><small>{transaction['date']} · {safe_cat}</small>",
                unsafe_allow_html=True,
            )

    with st.expander("✏️ 快速记一笔"):
        with st.form("quick_expense", clear_on_submit=True):
            form_cols = st.columns([2, 1])
            with form_cols[0]:
                item = st.text_input("花了什么", placeholder="奶茶")
            with form_cols[1]:
                amount = st.number_input("金额", min_value=0.0, max_value=1_000_000.0, step=0.01, format="%.2f")
            category = st.selectbox("分类", EXPENSE_CATEGORIES)
            if st.form_submit_button("📝 记录"):
                if not item or amount <= 0:
                    st.warning("请填写消费项目并输入大于 0 的金额")
                else:
                    try:
                        add_expense(item, amount, category)
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        toast_and_rerun(f"已记录：{item} ¥{amount:.2f}（{category}）", "💾")

    with st.expander("⚙️ 预算设置"):
        new_budget = st.number_input(
            "月预算 (元)",
            value=float(finance["monthly_budget"] or 0),
            min_value=0.0,
            max_value=1_000_000.0,
            step=100.0,
            format="%.2f",
        )
        if st.button("保存预算"):
            try:
                set_budget(new_budget)
            except ValueError as exc:
                st.error(str(exc))
            else:
                toast_and_rerun("本月预算已更新。", "💰")


def _health_block() -> None:
    health = get_health()
    st.markdown("### 今日健康")
    if health["demo"]:
        st.caption("演示模式 · 含示例数据")

    hcol1, hcol2 = st.columns(2)
    with hcol1:
        st.metric(
            "步数",
            f"{health['today_steps']:,}" if health["today_steps"] is not None else "未记录",
            delta=f"目标 {health['step_goal']:,}",
            border=True,
        )
    with hcol2:
        st.metric("睡眠", f"{health['sleep_hours']:g}h" if health["sleep_hours"] is not None else "未记录",
                  delta=health["sleep_quality"], border=True)

    hcol3, hcol4 = st.columns(2)
    with hcol3:
        st.metric("喝水", f"{health['water_cups']}/{health['water_goal']}杯", border=True)
    with hcol4:
        st.metric("本周活动", f"{health['exercise_this_week']}/{health['exercise_goal']}天", border=True)

    st.caption(f"训练 {health['week_minutes']} 分钟 · 心情 {health['mood'] or '未记录'} · 连续记录 {health['checkin_streak']} 天")

    st.markdown("**快速打卡**")
    with st.container(key="sidebar-quick-actions"):
        water, activity = st.columns(2, wrap=False)
        if water.button("喝水 +1 杯", width="stretch", key="sidebar-water-checkin"):
            increment_water()
            total = get_health()["water_cups"]
            toast_and_rerun(f"喝水 +1，已喝 {total} 杯！", "💧")

        exercise_done = health.get("last_exercise") == campus_today().isoformat()
        btn_label = "已打卡" if exercise_done else "运动打卡"
        if activity.button(btn_label, disabled=exercise_done, width="stretch", key="sidebar-activity-checkin"):
            log_exercise()
            toast_and_rerun("运动打卡成功，已保存", "🎉")

        mood, save = st.columns([1.2, 1], vertical_alignment="center", wrap=False)
        selected_mood = mood.selectbox(
            "心情",
            _MOOD_OPTIONS,
            label_visibility="collapsed",
            key="mood_select",
        )
        if save.button("记录心情", width="stretch", key="sidebar-mood-checkin"):
            log_mood(selected_mood)
            toast_and_rerun(f"{selected_mood} 心情记录成功！", "✨")

    with st.expander("😴 记录睡眠"):
        sleep_input_hours = st.number_input(
            "睡眠时长 (小时)",
            min_value=0.0,
            max_value=24.0,
            value=float(health["sleep_hours"]) if health["sleep_hours"] is not None else None,
            step=0.5,
            format="%.1f",
            key="sidebar_sleep_hours",
        )
        qualities = ["很好", "良好", "一般", "较差", "很差"]
        prior_quality = health.get("sleep_quality")
        sleep_input_quality = st.selectbox(
            "睡眠质量",
            qualities,
            index=qualities.index(prior_quality) if prior_quality in qualities else 2,
            key="sidebar_sleep_quality",
        )
        if st.button("💤 保存睡眠", key="sidebar_sleep_btn", disabled=sleep_input_hours is None):
            log_sleep(sleep_input_hours, sleep_input_quality)
            toast_and_rerun(f"已记录睡眠：{sleep_input_hours}h，质量「{sleep_input_quality}」", "💤")

    with st.expander("🎯 运动目标设置"):
        goal_options = list(range(1, 8))
        current_goal = health["exercise_goal"]
        default_idx = goal_options.index(current_goal) if current_goal in goal_options else 0
        new_goal = st.selectbox("每周活动天数", goal_options, index=default_idx)
        if st.button("保存运动目标"):
            set_exercise_goal(new_goal)
            toast_and_rerun(f"运动目标已更新为每周 {new_goal} 天", "🎯")


def _todo_block() -> None:
    todos = get_todos()
    pending = [todo for todo in todos if not todo["done"]]
    done_todos = [todo for todo in todos if todo["done"]]

    st.markdown(f"### 待办事项 ({len(pending)})")
    for todo in pending:
        _render_todo_checkbox(todo)

    if not pending:
        st.info("🎉 所有待办已完成！")

    if done_todos:
        with st.expander(f"✅ 已完成 ({len(done_todos)})", expanded=False):
            for todo in done_todos:
                _render_todo_checkbox(todo)


def _render_todo_checkbox(todo: dict) -> None:
    priority = todo["priority"]
    title = todo["task"]
    if todo["done"]:
        for color, gray in _PRIORITY_GRAY.items():
            priority = priority.replace(color, gray)
        title = f"~~{title}~~"
    deadline = todo.get("deadline_at", todo["deadline"])
    render_saved_checkbox(f"{priority} {title}（{deadline}）", key=f"todo_{todo['id']}",
                          checked=todo["done"], on_change=partial(_change_todo, todo["id"], todo["task"]))


def _change_todo(todo_id: int, title: str, done: bool) -> None:
    update_todo_status(todo_id, done)
    st.toast(f"{'完成' if done else '已恢复'}：{title}", icon="🎉" if done else "🔄")


def _exam_block() -> None:
    exams = get_upcoming_exams()
    if not exams:
        return
    st.markdown("### 考试倒计时")
    for exam in exams:
        countdown = "今天！" if exam["days_left"] == 0 else f"{exam['days_left']} 天后"
        msg = f"**{exam['course']}** · {countdown}\n📍 {exam['location']}"
        if exam["days_left"] == 0:
            st.error(f"🔴 {msg}")
        elif exam["days_left"] <= 3:
            st.error(f"🔴 {msg}！")
        elif exam["days_left"] <= 7:
            st.warning(f"🟡 {msg}")
        else:
            st.info(f"🔵 {msg}")


def _clear_chat_block() -> None:
    if st.button("🔄 清除通用对话", width="stretch"):
        clear_general_chat()
        toast_and_rerun("通用对话已清除", "🔄")


def _demo_reset_block() -> None:
    if os.getenv("APP_MODE", "").lower() != "demo":
        return
    st.caption("🧪 DEMO 模式工具")
    if st.button("🧹 一键重置 demo 数据", width="stretch"):
        from tools.reset_demo import reset

        reset()
        if job := st.session_state.get("suat_sync_job"):
            job.cancelled.set()
        model_settings = {key: st.session_state[key] for key in ("chat_provider", "vision_provider")
                          if key in st.session_state}
        st.session_state.clear()
        st.session_state.update(model_settings)
        toast_and_rerun("demo 数据已重置到 seed 态", "🧹")


def _dev_info_block() -> None:
    if os.getenv("APP_MODE", "").lower() != "demo":
        return
    with st.expander("🧪 开发者信息（observability）", expanded=False):
        from agent.executor import recent_tool_calls
        from proactive import events as proactive_events

        st.caption("最近 5 次工具调用（按时间倒序）")
        calls = list(reversed(recent_tool_calls()))
        if calls:
            for call in calls:
                ok_tag = "✅" if call.get("ok") else "⚠️"
                summary = str(call.get("result", ""))[:80]
                st.code(
                    f"{ok_tag} [{call['at']}] {call['name']}({call['args']})\n  → {summary}",
                    language=None,
                )
        else:
            st.caption("(尚无调用)")

        st.caption("最近 3 条主动事件（含已读）")
        events = proactive_events.list_all()[:3]
        if events:
            for event in events:
                st.code(
                    f"[{event.severity}] {event.title} ({event.dedupe_key})\n  reason: {event.reason}",
                    language=None,
                )
        else:
            st.caption("(尚无事件)")


def render_sidebar() -> None:
    with st.sidebar:
        st.markdown(
            '<div class="sidebar-brand">'
            f'<span class="sidebar-brand-icon">{ICON_CAP}</span>'
            f'<div><div class="sidebar-brand-title">{APP_NAME}</div>'
            '<div class="sidebar-brand-subtitle">你的大学生活智能操作系统</div></div>'
            '</div>',
            unsafe_allow_html=True,
        )
        st.divider()
        _api_status()
        st.divider()
        _today_schedule_block()
        st.divider()
        _finance_block()
        st.divider()
        _health_block()
        st.divider()
        _todo_block()
        st.divider()
        _exam_block()
        st.divider()
        _clear_chat_block()
        _demo_reset_block()
        _dev_info_block()
