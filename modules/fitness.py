"""Recorded daily health measurements and individual training sessions."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from math import isfinite
import os
from uuid import uuid4

from modules.persistence import edit_user_data, load_user_data, save_health_day
from modules.schedule_import import CAMPUS_TZ
from modules.seed_data import build_health_history_seed, build_health_today_base

SPORTS = ("跑步", "步行", "骑行", "游泳", "力量训练", "球类", "瑜伽", "其他")
SLEEP_QUALITIES = ("很好", "良好", "一般", "较差", "很差")


def _today() -> date:
    return datetime.now(CAMPUS_TZ).date()


def _record_day(value) -> date:
    if value is None:
        return _today()
    if isinstance(value, datetime):
        value = value.date()
    elif not isinstance(value, date):
        try:
            value = date.fromisoformat(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("日期须为 YYYY-MM-DD。") from exc
    if value > _today():
        raise ValueError("请选择今天或过去的记录日期。")
    return value


def save_workout(sport: str, minutes: int, *, day=None, distance_km=None, note="", record_id=None) -> dict:
    if not isinstance(sport, str) or not 1 <= len(sport.strip()) <= 40:
        raise ValueError("请输入 1–40 字的运动项目。")
    if type(minutes) is not int or not 1 <= minutes <= 1440:
        raise ValueError("训练时长须为 1–1440 分钟的整数。")
    if distance_km is not None and (type(distance_km) not in (int, float) or not isfinite(distance_km)
                                    or not 0 < distance_km <= 1000):
        raise ValueError("距离须为大于 0 且不超过 1000 公里。")
    if not isinstance(note, str) or len(note) > 300:
        raise ValueError("训练备注最多 300 字。")
    record = {"date": _record_day(day).isoformat(), "sport": sport.strip(), "minutes": minutes,
              "distance_km": round(distance_km, 2) if distance_km is not None else None, "note": note.strip()}
    with edit_user_data() as data:
        workouts = data["workouts"]
        if record_id is None:
            record["id"] = uuid4().hex
            workouts.insert(0, record)
        else:
            stored = next((row for row in workouts if row["id"] == record_id), None)
            if stored is None:
                raise ValueError("找不到这次训练，请刷新后重试。")
            stored.update(record)
            record = dict(stored)
    return record


def delete_workout(record_id: str) -> None:
    with edit_user_data() as data:
        workouts = data["workouts"]
        for index, row in enumerate(workouts):
            if row["id"] == record_id:
                workouts.pop(index)
                return
        raise ValueError("这次训练已经不存在。")


def record_daily_metrics(day: date, *, steps=None, sleep=None, water=None, sleep_quality=None) -> None:
    updates = {}
    if steps is not None:
        if type(steps) is not int or not 0 <= steps <= 200_000:
            raise ValueError("步数须为 0–200000 的整数。")
        updates["steps"] = steps
    if sleep is not None:
        if type(sleep) not in (int, float) or not isfinite(sleep) or not 0 <= sleep <= 24:
            raise ValueError("睡眠时长须为 0–24 小时。")
        if sleep_quality is not None and sleep_quality not in SLEEP_QUALITIES:
            raise ValueError("请选择有效的睡眠质量。")
        updates.update(sleep_hours=sleep, sleep_quality=sleep_quality)
    if water is not None:
        if type(water) is not int or not 0 <= water <= 100:
            raise ValueError("喝水杯数须为 0–100 的整数。")
        updates["water_cups"] = water
    if not updates:
        raise ValueError("至少填写一种要保存的记录。")
    save_health_day(_record_day(day).isoformat(), updates)


def save_training_goals(days: int, minutes: int, steps: int) -> None:
    if type(days) is not int or not 1 <= days <= 7:
        raise ValueError("每周活动天数目标须为 1–7 天。")
    if type(minutes) is not int or not 0 <= minutes <= 1440:
        raise ValueError("每周训练时长目标须为 0–1440 分钟。")
    if type(steps) is not int or not 100 <= steps <= 200_000:
        raise ValueError("每日步数目标须为 100–200000。")
    with edit_user_data() as data:
        data.update(exercise_goal=days, exercise_minutes_goal=minutes or None, step_goal=steps)


def get_health(*, data: dict | None = None) -> dict:
    data = load_user_data() if data is None else data
    today = _today()
    iso = today.isoformat()
    demo = os.getenv("APP_MODE", "").lower() == "demo"
    recorded = dict(data["health_days"])
    active = data["health_overrides"]
    if active.get("override_date") and len(active) > 1:
        recorded[active["override_date"]] = {key: value for key, value in active.items() if key != "override_date"}

    workouts = sorted(data["workouts"], key=lambda row: row["date"], reverse=True)
    workout_days = {row["date"] for row in workouts}
    marked_days = {day for day, fields in recorded.items() if fields.get("exercise_today")}
    measured_days = set(recorded) | workout_days
    visible = {}
    if demo:
        sample = build_health_today_base()
        visible[iso] = {"steps": sample["steps"], "water_cups": sample["water_cups"],
                        "sleep_hours": sample["sleep_hours"], "sleep_quality": sample["sleep_quality"],
                        "mood": sample["mood"]}
        for offset, row in enumerate(build_health_history_seed(), 1):
            visible[(today - timedelta(days=offset)).isoformat()] = {
                "steps": row["steps"], "sleep_hours": row["sleep"], "water_cups": row["water"],
                "mood": row["mood"], "exercise_today": row["exercise"],
            }
    for day, fields in recorded.items():
        visible[day] = {**visible.get(day, {}), **fields}

    week_start = (today - timedelta(days=today.weekday())).isoformat()
    sessions = [row for row in workouts if week_start <= row["date"] <= iso]
    active_days = marked_days | workout_days | {day for day, fields in visible.items() if fields.get("exercise_today")}
    active_this_week = sum(week_start <= day <= iso for day in active_days)
    legacy = data["exercise_weekly"]
    dated_checkins = sum(week_start <= day <= iso for day in marked_days)
    undated_checkins = max(0, legacy.get("count", 0) - dated_checkins) if legacy.get("week_start") == week_start else 0

    history = []
    for offset in range(7):
        day = (today - timedelta(days=offset)).isoformat()
        fields = visible.get(day, {})
        history.append({"date": day, "steps": fields.get("steps"), "sleep": fields.get("sleep_hours"),
                        "water": fields.get("water_cups"), "exercise": day in active_days, "mood": fields.get("mood")})

    steps_goal = data.get("step_goal") or 8000
    missed = 0
    for entry in history:
        if entry["steps"] is None or entry["steps"] >= steps_goal:
            break
        missed += 1
    streak = 0
    day = today if iso in measured_days else today - timedelta(days=1)
    while day.isoformat() in measured_days:
        streak += 1
        day -= timedelta(days=1)
    fields = visible.get(iso, {})
    last = max((day for day in active_days if day <= iso), default=None)
    distances = [row["distance_km"] for row in sessions if row["distance_km"] is not None]
    return {
        "demo": demo, "today_steps": fields.get("steps"), "step_goal": steps_goal,
        "sleep_hours": fields.get("sleep_hours"), "sleep_quality": fields.get("sleep_quality"),
        "water_cups": fields.get("water_cups", 0), "water_goal": 8, "mood": fields.get("mood"),
        "last_exercise": last, "checkin_streak": streak, "history": history,
        "exercise_this_week": min(7, active_this_week + undated_checkins), "exercise_goal": data.get("exercise_goal") or 3,
        "exercise_target_miss_streak": missed, "exercise_minutes_goal": data.get("exercise_minutes_goal"),
        "workouts": workouts, "week_workouts": sessions, "week_start": week_start,
        "fitness_plan": data["fitness_plan"],
        "week_minutes": sum(row["minutes"] for row in sessions),
        "week_distance_km": round(sum(distances), 2) if distances else None,
        "undated_checkins": undated_checkins,
        "quick_checkin_dates": sorted(marked_days - workout_days, reverse=True),
    }
