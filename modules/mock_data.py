"""
UniLife OS — Mock 数据聚合层

职责（R1 重构后）：
- 聚合 seed_data 的静态模板 + persistence 的增量 overlay，输出 app.py / tools.py 使用的 `get_*()` 快照。
- 只做组装，不再承载模板常量。
- 暴露 build_context_summary 作为 re-export，app.py / prompts 导入路径不变。

与 R1 前的差异：
- 所有 base_* 模板已搬到 modules.seed_data，日期字段改为相对 datetime.now() 动态生成。
- build_context_summary 已搬到 modules.context_builder；本文件仅 re-export 保持向后兼容。
"""
from __future__ import annotations

from datetime import datetime, timedelta

from modules.persistence import (
    get_extra_todos, load_user_data,
)
from modules.seed_data import (
    build_todos_seed,
    build_exams_seed,
    build_travel_seed,
    build_travel_itinerary_seed,
)
from modules.context_builder import build_context_summary  # re-export
from modules.finance import get_finance  # re-export
from modules.fitness import get_health  # re-export
from modules.schedule import get_schedule, get_today_schedule  # re-export


def get_todos(*, data: dict | None = None) -> list[dict]:
    """待办列表 = seed 7 条 + 用户新增 - 7 天前过期项，合并完成状态覆盖。"""
    data = load_user_data() if data is None else data
    todos = build_todos_seed(datetime.now().date())

    overrides = data["todos"]
    for t in todos:
        tid = str(t["id"])
        if tid in overrides:
            t["done"] = overrides[tid]

    extra = [dict(row) for row in get_extra_todos(data)]
    for t in extra:
        tid = str(t["id"])
        if tid in overrides:
            t["done"] = overrides[tid]
    todos.extend(extra)

    today = datetime.now().date()
    cutoff = today - timedelta(days=7)
    todos = [t for t in todos if datetime.strptime(t["deadline"], "%Y-%m-%d").date() >= cutoff]
    return todos


def get_upcoming_exams() -> list[dict]:
    """近期考试（动态倒计时，过滤已过期）。"""
    today = datetime.now().date()
    raw = build_exams_seed(today)
    exams = []
    for e in raw:
        exam_date = datetime.strptime(e["date"], "%Y-%m-%d").date()
        days_left = (exam_date - today).days
        if days_left >= 0:
            exams.append({**e, "days_left": days_left, "is_today": days_left == 0})
    return exams


def get_travel_plan(*, data: dict | None = None) -> dict | None:
    """旅行计划 = seed + persistence overrides。返回 None 表示计划被删除。"""
    data = load_user_data() if data is None else data
    overrides = data["travel_overrides"]
    if overrides.get("deleted"):
        return None

    today = datetime.now().date()
    base = build_travel_seed(today)
    base_itinerary = build_travel_itinerary_seed()

    for key in ("trip_name", "date", "budget", "status", "companions", "packing_list"):
        if key in overrides:
            base[key] = overrides[key]

    if isinstance(base["companions"], str):
        base["companions"] = [
            c.strip()
            for c in base["companions"].replace("，", "、").split("、")
            if c.strip()
        ]

    deleted_idxs = set(data["deleted_itinerary_idxs"])
    updates = data["itinerary_updates"]
    itinerary = []
    for i, stop in enumerate(base_itinerary):
        if i in deleted_idxs:
            continue
        idx_str = str(i)
        if idx_str in updates:
            stop = dict(stop)
            for k, v in updates[idx_str].items():
                stop[k] = v
        itinerary.append(stop)

    itinerary.extend(data["extra_itinerary"])
    total_cost = sum(s.get("cost", 0) for s in itinerary)

    base["itinerary"] = itinerary
    base["total_estimated_cost"] = total_cost
    return base


def get_alerts(*, data: dict | None = None) -> list[dict]:
    """
    主动关怀提醒（R3 起由 proactive 引擎产出）。

    本函数是薄兼容层：
    - 先触发一次扫描（`proactive.engine.scan_and_persist`）确保事件最新。
    - 再读取 `list_unread(limit=5)` 作为 UI / LLM context 的数据源。
    - 映射为历史 alert dict（含 severity/icon/title/message），保持 app.py `render_alerts()`
      原有调用路径不变。
    - 额外保留 `suggested_action` / `dedupe_key` 字段，R4 UI 可直接用。

    注意：message 含 HTML <strong>，渲染路径 unsafe_allow_html；context_builder 会在注入
    LLM 前剥离标签。
    """
    from proactive import engine  # 延迟导入避免循环依赖
    if data is None:
        engine.scan_safely()
        events = engine.list_unread(limit=5)
    else:
        events = engine.unread_for_snapshot(data, limit=5)

    icon_by_type = {
        "budget_risk": "💰",
        "todo_due": "🔥",
        "exam_near": "📝",
        "sleep_short": "😴",
        "exercise_missing": "🏃",
        "travel_packing": "🧳",
    }

    alerts: list[dict] = []
    for ev in events:
        alerts.append({
            "type": ev.event_type,
            "icon": icon_by_type.get(ev.event_type, "🔔"),
            "title": ev.title,
            "message": ev.reason,
            "suggested_action": ev.suggested_action,
            "dedupe_key": ev.dedupe_key,
            "severity": ev.severity,
        })
    return alerts
