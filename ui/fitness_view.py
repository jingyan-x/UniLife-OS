"""Training log, daily measurement entry and activity goals."""
from datetime import date, datetime

import pandas as pd
import streamlit as st

from modules.fitness import SPORTS, SLEEP_QUALITIES, delete_workout, get_health, record_daily_metrics, save_training_goals, save_workout
from modules.fitness_plan import training_conflicts
from modules.schedule_import import CAMPUS_TZ
from ui.components import ICON_CHART, render_empty_state, render_section_heading, toast_and_rerun
from ui.planning_tasks import render_fitness_plan


def render_fitness_view() -> None:
    render_section_heading("运动训练", ICON_CHART, "fitness-heading")
    health = get_health()
    today = datetime.now(CAMPUS_TZ).date()
    distance = f"{health['week_distance_km']:g} 公里" if health["week_distance_km"] is not None else "未记录"
    st.caption(f"本周自 {health['week_start']} 起" + (" · 演示模式，含示例健康数据" if health["demo"] else ""))
    with st.container(key="training-readings"):
        columns = st.columns(4)
        for column, label, value in zip(columns, ("活动天数", "详细训练", "记录时长", "记录距离"), (
            f"{health['exercise_this_week']}/{health['exercise_goal']} 天",
            f"{len(health['week_workouts'])} 次", f"{health['week_minutes']} 分钟", distance,
        )):
            column.metric(label, value)
    if health["undated_checkins"]:
        st.caption(f"本周还保留 {health['undated_checkins']} 天旧打卡，日期或训练时长未留存。")
    if goal := health["exercise_minutes_goal"]:
        st.progress(min(1.0, health["week_minutes"] / goal), text=f"每周时长目标 {health['week_minutes']}/{goal} 分钟")
    if plan := health["fitness_plan"]:
        with st.expander("已保存的训练与三餐计划"):
            render_fitness_plan(plan)
            if conflicts := training_conflicts(plan["training"], datetime.now(CAMPUS_TZ)):
                st.warning("当前课表有冲突，可在「健身与三餐」重新安排。\n\n" + "\n".join(conflicts))
    log, daily, goals = st.tabs(["训练日志", "每日记录", "训练目标"])
    with log:
        _render_training_log(health, today)
    with daily:
        _render_daily(health, today)
    with goals:
        _render_goals(health)


def _render_training_log(health: dict, today: date) -> None:
    if health["week_workouts"]:
        frame = pd.DataFrame(health["week_workouts"])
        st.bar_chart(frame.groupby("date")["minutes"].sum().rename("已记录分钟"))
        stats = frame.groupby("sport", as_index=False).agg(场次=("id", "count"), 分钟=("minutes", "sum"),
                                                           公里=("distance_km", lambda series: series.sum(min_count=1)))
        st.dataframe(stats.rename(columns={"sport": "本周项目"}), hide_index=True, width="stretch")
    elif health["workouts"]:
        st.caption("本周还没有详细训练。可在下方补录项目与时长。")
    else:
        render_empty_state("training-spot", "还没有训练记录", "展开「新增训练」记录运动项目和时长。")

    with st.expander("新增训练"):
        _workout_form(today)
    workouts = health["workouts"]
    sports = sorted({row["sport"] for row in workouts})
    selected_sport = st.selectbox("筛选训练项目", ("全部", *sports))
    rows = [row for row in workouts if selected_sport in ("全部", row["sport"])]
    if rows:
        st.dataframe(pd.DataFrame([
            {"日期": row["date"], "项目": row["sport"], "分钟": row["minutes"], "公里": row["distance_km"], "备注": row["note"]}
            for row in rows
        ]), hide_index=True, width="stretch")
        editable = {row["id"]: row for row in rows}
        with st.expander("修改或删除训练"):
            selected = st.selectbox("选择要编辑的训练", list(editable), format_func=lambda key:
                                    f"{editable[key]['date']} · {editable[key]['sport']} · {editable[key]['minutes']} 分钟 · {key[-4:]}")
            _workout_form(today, editable[selected])
            confirm = st.checkbox("确认删除所选训练", key=f"confirm_training_{selected}")
            if st.button("删除这次训练", disabled=not confirm, key=f"delete_training_{selected}"):
                try:
                    delete_workout(selected)
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    toast_and_rerun("已删除所选训练。", "🏃")
    if health["quick_checkin_dates"]:
        with st.expander("无详细时长的活动打卡"):
            st.dataframe(pd.DataFrame({"打卡日期": health["quick_checkin_dates"]}), hide_index=True, width="stretch")


def _workout_form(today: date, record: dict | None = None) -> None:
    row = record or {}
    sport = row.get("sport", SPORTS[0])
    options = list(dict.fromkeys((*SPORTS, sport)))
    stored_distance = row.get("distance_km")
    with st.form(f"training_{row.get('id', 'new')}", clear_on_submit=record is None):
        first, second = st.columns(2)
        day = first.date_input("训练日期", value=date.fromisoformat(row["date"]) if record else today, max_value=today)
        sport = second.selectbox("运动项目", options, index=options.index(sport), accept_new_options=True)
        minutes = first.number_input("训练分钟", min_value=1, max_value=1440, value=row.get("minutes", 30))
        distance = second.number_input("距离（公里，选填）", min_value=0.0, max_value=1000.0,
                                       value=None if stored_distance is None else float(stored_distance), step=0.1, format="%.2f")
        note = st.text_input("训练备注", value=row.get("note", ""), max_chars=300)
        if st.form_submit_button("保存训练", type="primary"):
            try:
                result = save_workout(sport, minutes, day=day, distance_km=distance or None, note=note, record_id=row.get("id"))
            except ValueError as exc:
                st.error(str(exc))
            else:
                toast_and_rerun(f"已保存 {result['sport']}训练 {result['minutes']} 分钟。", "🏃")


def _render_daily(health: dict, today: date) -> None:
    st.dataframe(pd.DataFrame([{"日期": row["date"], "步数": row["steps"], "睡眠（小时）": row["sleep"],
                                "饮水（杯）": row["water"]} for row in health["history"]]), hide_index=True, width="stretch")
    with st.form("fitness_backfill", clear_on_submit=True):
        first, second = st.columns(2)
        day = first.date_input("补录日期", value=today, max_value=today)
        steps = second.number_input("补录步数", min_value=0, max_value=200_000, value=None, step=100)
        sleep = first.number_input("补录睡眠（小时）", min_value=0.0, max_value=24.0, value=None, step=0.5)
        quality = second.selectbox("补录睡眠质量", ("未填写", *SLEEP_QUALITIES))
        water = st.number_input("补录饮水（杯）", min_value=0, max_value=100, value=None)
        st.caption("填写的指标会覆盖该日期相应的记录。")
        if st.form_submit_button("保存每日记录"):
            try:
                record_daily_metrics(day, steps=steps, sleep=sleep, water=water,
                                     sleep_quality=None if quality == "未填写" else quality)
            except ValueError as exc:
                st.error(str(exc))
            else:
                toast_and_rerun(f"已保存 {day} 的健康记录。", "💾")


def _render_goals(health: dict) -> None:
    with st.form("fitness_goals"):
        first, second, third = st.columns(3)
        days = first.number_input("每周活动天数目标", min_value=1, max_value=7, value=health["exercise_goal"])
        minutes = second.number_input("每周目标分钟", min_value=0, max_value=1440,
                                      value=health["exercise_minutes_goal"] or 0, step=5, help="0 表示暂不设时长目标。")
        steps = third.number_input("每日步数目标", min_value=100, max_value=200_000, value=health["step_goal"], step=100)
        if st.form_submit_button("保存训练目标"):
            try:
                save_training_goals(days, minutes, steps)
            except ValueError as exc:
                st.error(str(exc))
            else:
                toast_and_rerun("训练目标已更新。", "🎯")
