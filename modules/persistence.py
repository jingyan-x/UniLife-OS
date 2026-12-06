"""
UniLife OS — JSON 数据持久化层
设计原则：mock_data 提供基础数据，persistence 只保存用户的增量修改。
存储文件：data/user_data.json
"""
from __future__ import annotations

import json
from copy import deepcopy
import tempfile
import os
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from datetime import datetime, timedelta
from threading import RLock
from uuid import uuid4

BASE_DIR = Path(__file__).resolve().parents[1]
from modules.schedule_import import CAMPUS_TZ

DEMO_DATA_FILENAME = "demo_user_data.json"
DATA_DIR = BASE_DIR / "data"
DATA_FILE = DATA_DIR / (DEMO_DATA_FILENAME if os.getenv("APP_MODE", "").lower() == "demo" else "user_data.json")
_DATA_LOCK = RLock()
_workspace_data = ContextVar("unilife_workspace_data", default=None)

_DEFAULT_DATA = {
    "todos": {},            # {todo_id: bool} — 完成状态覆盖
    "extra_transactions": [],  # 用户新增的消费记录
    "health_overrides": {},    # {"water_cups": n, "exercise_today": bool, "mood": "..."}
    "health_days": {},
    "workouts": [],
    "fitness_plan": {},
    "exercise_minutes_goal": None,
    "step_goal": None,
    "chat_messages": [],       # 对话历史
    "chat_revision": "",
    "submission_task": {},
    "planning_tasks": {},
    "opportunity_calendar": {},
    "opportunity_topics": [],
    "course_skips": {},
    "packing_checked": [],     # 旅行必带清单已勾选项
    "extra_todos": [],         # 用户通过 Agent 新增的待办事项
    "extra_courses": [],       # 用户新增的课程
    "imported_courses": [],    # 文件导入的课表基线
    "schedule_source": None,   # 最近使用的个人导入来源
    "next_course_id": 101,
    "deleted_course_ids": [],  # 被删除的 mock 课程 ID
    "course_updates": {},      # {course_id: {field: new_value}} 课程修改记录
    "monthly_budget": None,    # 月预算（None 表示未设置，用 mock 默认值 2000）
    "monthly_budgets": {},
    "category_budgets": {},
    "exercise_weekly": {"week_start": None, "count": 0},  # 本周运动计数（跨天累计、跨周重置）
    "exercise_goal": None,        # 每周运动目标次数（None 表示未设置，默认 3）
    "travel_overrides": {},       # {field: new_value} 旅行计划顶层字段覆盖
    "extra_itinerary": [],        # 用户新增的行程站点
    "deleted_itinerary_idxs": [], # 被删除的 mock 行程站点索引
    "itinerary_updates": {},      # {idx_str: {field: value}} 行程站点修改
    # --- R3 主动关怀引擎 ---
    "proactive_events": [],    # [{event_type, severity, title, reason, suggested_action, dedupe_key, created_at}]
    "proactive_read_keys": [], # 用户已标记「已读」的 dedupe_key 列表
}


class DataFileError(ValueError):
    """The existing data file could not be loaded safely."""


@contextmanager
def workspace_data(values):
    """Bind shared business operations to a caller-owned transaction."""
    data = {**deepcopy(_DEFAULT_DATA), **deepcopy(values)}
    token = _workspace_data.set(data)
    try:
        yield data
    finally:
        _workspace_data.reset(token)


def _serialized(fn):
    @wraps(fn)
    def locked(*args, **kwargs):
        with _DATA_LOCK:
            return fn(*args, **kwargs)
    return locked


@_serialized
def load_user_data() -> dict:
    """从 JSON 加载用户数据，不存在则用默认结构初始化。"""
    scoped = _workspace_data.get()
    if scoped is not None:
        return deepcopy(scoped)
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return _init_default_data()
    except (json.JSONDecodeError, UnicodeError, OSError) as exc:
        raise DataFileError(f"无法读取 {DATA_FILE.name}。原文件已保留。") from exc
    if not isinstance(data, dict):
        raise DataFileError(f"{DATA_FILE.name} 的根数据须为 JSON 对象。原文件已保留。")
    for key, default in _DEFAULT_DATA.items():
        if key in data and isinstance(default, (list, dict)) and not isinstance(data[key], type(default)):
            raise DataFileError(f"{DATA_FILE.name} 的 {key} 数据格式无效。原文件已保留。")
        if key not in data:
            data[key] = deepcopy(default)
    legacy = [record for record in data["extra_transactions"] if isinstance(record, dict) and not record.get("id")]
    if legacy:
        for record in legacy:
            record["id"] = uuid4().hex
        save_user_data(data)
    return data


@_serialized
def save_user_data(data: dict):
    """保存用户数据到 JSON 文件（原子写入：先写临时文件再重命名，防止写入中断导致数据损坏）。"""
    scoped = _workspace_data.get()
    if scoped is not None:
        scoped.update(deepcopy(data))
        return
    _write_user_data(DATA_FILE, data)


def _write_user_data(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def _init_default_data() -> dict:
    """用默认结构初始化并保存。"""
    data = deepcopy(_DEFAULT_DATA)
    save_user_data(data)
    return data


@_serialized
def reset_demo_data() -> Path:
    path = DATA_DIR / DEMO_DATA_FILENAME
    data = deepcopy(_DEFAULT_DATA)
    data["chat_revision"] = uuid4().hex
    _write_user_data(path, data)
    return path


@contextmanager
def edit_user_data():
    """Commit a complete update under the same lock as the JSON store."""
    with _DATA_LOCK:
        data = load_user_data()
        yield data
        save_user_data(data)


# ========== 便捷操作函数 ==========

def _ensure_today_overrides(data: dict) -> dict:
    """确保 health_overrides 是当天的数据，跨天自动重置所有健康打卡。"""
    overrides = data.setdefault("health_overrides", {})
    today = datetime.now(CAMPUS_TZ).date().isoformat()
    if overrides.get("override_date") != today:
        if previous := overrides.get("override_date"):
            data["health_days"][previous] = {key: value for key, value in overrides.items() if key != "override_date"}
        data["health_overrides"] = {"override_date": today}
    return data["health_overrides"]


@_serialized
def update_todo_status(todo_id: int, done: bool):
    """更新待办完成状态。"""
    data = load_user_data()
    data["todos"][str(todo_id)] = done
    save_user_data(data)


def add_expense(item: str, amount: float, category: str):
    from modules.finance import save_transaction

    return save_transaction(item, amount, category)


@_serialized
def increment_water():
    """Add to the current day's recorded or demo water count."""
    data = load_user_data()
    overrides = _ensure_today_overrides(data)
    if "water_cups" not in overrides and os.getenv("APP_MODE", "").lower() == "demo":
        from modules.seed_data import build_health_today_base

        overrides["water_cups"] = build_health_today_base()["water_cups"]
    overrides["water_cups"] = overrides.get("water_cups", 0) + 1
    save_user_data(data)
    return overrides["water_cups"]


@_serialized
def log_steps(steps: int):
    """记录今日步数（跨天自动归零）。"""
    data = load_user_data()
    overrides = _ensure_today_overrides(data)
    overrides["steps"] = steps
    save_user_data(data)
    return steps


@_serialized
def log_sleep(hours: float, quality: str = "一般"):
    """记录昨晚睡眠（跨天自动归零）。"""
    data = load_user_data()
    overrides = _ensure_today_overrides(data)
    overrides["sleep_hours"] = hours
    overrides["sleep_quality"] = quality
    save_user_data(data)


@_serialized
def log_exercise() -> bool:
    """Add a quick activity check-in when today's training is not already recorded."""
    data = load_user_data()
    overrides = _ensure_today_overrides(data)
    today_key = overrides["override_date"]
    if overrides.get("exercise_today") or any(row["date"] == today_key for row in data["workouts"]):
        return False
    overrides["exercise_today"] = True

    # 累计本周运动次数（跨周自动重置）
    today = datetime.now(CAMPUS_TZ)
    week_start = (today - timedelta(days=today.weekday())).strftime("%Y-%m-%d")
    weekly = data.setdefault("exercise_weekly", {"week_start": None, "count": 0})
    if weekly.get("week_start") != week_start:
        weekly["week_start"] = week_start
        weekly["count"] = 1
    else:
        weekly["count"] = weekly.get("count", 0) + 1

    save_user_data(data)
    return True


@_serialized
def log_mood(mood: str):
    """心情记录（跨天自动归零）。"""
    data = load_user_data()
    overrides = _ensure_today_overrides(data)
    overrides["mood"] = mood
    save_user_data(data)


def save_health_day(day: str, fields: dict) -> None:
    with edit_user_data() as data:
        active = data["health_overrides"]
        if day == datetime.now(CAMPUS_TZ).date().isoformat():
            target = _ensure_today_overrides(data)
        elif active.get("override_date") == day:
            target = active
        else:
            target = data["health_days"].setdefault(day, {})
        target.update(fields)


def get_exercise_weekly() -> dict:
    """获取本周运动计数数据。"""
    data = load_user_data()
    return data.get("exercise_weekly", {"week_start": None, "count": 0})


@_serialized
def set_exercise_goal(goal: int):
    """设置每周运动目标次数。"""
    data = load_user_data()
    data["exercise_goal"] = goal
    save_user_data(data)


def get_exercise_goal():
    """获取每周运动目标次数，None 表示未设置（默认 3）。"""
    data = load_user_data()
    return data.get("exercise_goal")


@_serialized
def update_packing(item: str, checked: bool):
    """更新旅行必带清单勾选状态。"""
    data = load_user_data()
    packing = data.setdefault("packing_checked", [])
    if checked and item not in packing:
        packing.append(item)
    elif not checked and item in packing:
        packing.remove(item)
    save_user_data(data)


MAX_PERSISTED_MESSAGES = 50  # 持久化对话历史上限


@_serialized
def save_chat_history(messages: list[dict], *, expected_revision: str | None = None) -> bool:
    """Save a bounded history if it still matches the turn's starting revision."""
    data = load_user_data()
    if expected_revision is not None and data["chat_revision"] != expected_revision:
        return False
    data["chat_messages"] = [
        _json_safe_message(m)
        for m in messages[-MAX_PERSISTED_MESSAGES:]
    ]
    data["chat_revision"] = uuid4().hex
    save_user_data(data)
    return True


def load_chat_history() -> list[dict]:
    """加载对话历史。"""
    return load_chat_snapshot()[0]


def load_chat_snapshot() -> tuple[list[dict], str]:
    """Read the messages and their revision from the same durable snapshot."""
    data = load_user_data()
    return data["chat_messages"], data["chat_revision"]


def _json_safe_message(message: dict) -> dict:
    """返回可 JSON 序列化的聊天消息，避免图片 bytes 写入历史导致保存失败。"""
    safe = {}
    for key, value in message.items():
        if key == "_image_preview":
            continue
        safe[key] = _json_safe_value(value)
    return safe


def _json_safe_value(value):
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, list):
        return [_json_safe_value(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe_value(v) for k, v in value.items()}
    return str(value)


def clear_chat_history():
    """清空对话历史。"""
    save_chat_history([])


def get_todo_overrides() -> dict:
    """获取待办状态覆盖字典 {todo_id_str: bool}。"""
    data = load_user_data()
    return data.get("todos", {})


def get_extra_transactions() -> list[dict]:
    """获取用户新增的消费记录。"""
    data = load_user_data()
    return data.get("extra_transactions", [])


def get_health_overrides() -> dict:
    """获取健康数据覆盖。"""
    data = load_user_data()
    return data.get("health_overrides", {})


def get_packing_checked() -> list[str]:
    """获取旅行清单已勾选项。"""
    data = load_user_data()
    return data.get("packing_checked", [])


@_serialized
def add_todo(task: str, deadline: str, priority: str = "🟢 普通", category: str = "生活") -> dict:
    """新增一个待办事项，自动分配递增 ID。"""
    with edit_user_data() as data:
        return append_todo(data, task, deadline, priority, category)


def append_todo(data: dict, task: str, deadline: str, priority: str, category: str) -> dict:
    """Append a to-do inside a caller's data transaction."""
    extra = data.setdefault("extra_todos", [])
    # ID 从 max(7, 已有 extra ID) + 1 开始，避免与 mock 数据冲突
    existing_ids = [t["id"] for t in extra] if extra else [7]
    new_id = max(max(existing_ids), 7) + 1
    todo = {
        "id": new_id,
        "task": task,
        "deadline": deadline,
        "priority": priority,
        "done": False,
        "category": category,
    }
    extra.append(todo)
    return todo


def get_extra_todos(data: dict | None = None) -> list[dict]:
    """List recent to-dos while retaining the stored history."""
    cutoff = datetime.now(CAMPUS_TZ).date() - timedelta(days=7)
    filtered = []
    for t in (load_user_data() if data is None else data)["extra_todos"]:
        try:
            deadline = datetime.strptime(t["deadline"], "%Y-%m-%d").date()
        except (KeyError, TypeError, ValueError):
            continue
        if deadline >= cutoff:
            filtered.append(t)
    return filtered


# ========== 课表相关操作 ==========

@_serialized
def add_course(weekday: str, time: str, course: str, location: str,
               teacher: str = "", course_type: str = "选修") -> dict:
    """新增一门课程，自动分配递增 ID（从 101 开始，避免与 mock 1~10 冲突）。"""
    data = load_user_data()
    extra = data.setdefault("extra_courses", [])
    record = {
        "id": allocate_course_ids(data, 1).start,
        "weekday": weekday,
        "time": time,
        "course": course,
        "location": location,
        "teacher": teacher,
        "type": course_type,
    }
    extra.append(record)
    save_user_data(data)
    return record


def allocate_course_ids(data: dict, count: int) -> range:
    largest_id = max((row["id"] for key in ("extra_courses", "imported_courses") for row in data[key]),
                     default=100)
    start = max(data["next_course_id"], largest_id + 1)
    data["next_course_id"] = start + count
    return range(start, start + count)


@_serialized
def add_course_records(courses: list[dict]) -> list[dict]:
    """Save an already validated batch of image courses in one transaction."""
    if not courses:
        return []
    data = load_user_data()
    extra = data["extra_courses"]
    known = {_course_key(row) for row in extra}
    accepted = []
    for course in courses:
        key = _course_key(course)
        if key not in known:
            accepted.append(course)
            known.add(key)
    if not accepted:
        return []
    ids = allocate_course_ids(data, len(accepted))
    records = [{"teacher": "", "type": "选修", **course, "id": course_id}
               for course_id, course in zip(ids, accepted)]
    extra.extend(records)
    save_user_data(data)
    return records


def _course_key(course: dict) -> tuple:
    return (course["weekday"], course["time"], course["course"], course.get("date"),
            course.get("term_start"), tuple(course.get("weeks", ())))


@_serialized
def import_courses(courses: list[dict], *, source: str, replace: bool = False) -> int:
    """Commit a validated import in one write and retain IDs and edits on matching rows."""
    if not courses:
        raise ValueError("课表导入需要至少一条课程记录")
    data = load_user_data()
    existing = {_course_key(row): row for row in data["imported_courses"]}
    manual = {_course_key(row) for row in data["extra_courses"]}
    incoming = {_course_key(row): row for row in courses if _course_key(row) not in manual}
    new_ids = iter(allocate_course_ids(data, len(incoming.keys() - existing.keys())))
    imported = {} if replace else dict(existing)
    for key, row in incoming.items():
        course_id = existing[key]["id"] if key in existing else next(new_ids)
        imported[key] = {**row, "id": course_id}
    removed_ids = {row["id"] for key, row in existing.items() if key not in imported}
    for course_id in removed_ids:
        data["course_updates"].pop(str(course_id), None)
        data["course_skips"].pop(str(course_id), None)
    data["deleted_course_ids"] = [i for i in data["deleted_course_ids"] if i not in removed_ids]
    data["imported_courses"] = list(imported.values())
    data["schedule_source"] = source
    save_user_data(data)
    return len(incoming.keys() - existing.keys())


@_serialized
def delete_course(course_id: int) -> bool:
    """删除手动课程，或为导入和演示课程记录删除标记。"""
    data = load_user_data()
    # 先检查是否在 extra_courses 中
    extra = data.setdefault("extra_courses", [])
    for i, c in enumerate(extra):
        if c["id"] == course_id:
            extra.pop(i)
            save_user_data(data)
            return True
    # 否则标记删除基线课程
    deleted = data.setdefault("deleted_course_ids", [])
    if course_id not in deleted:
        deleted.append(course_id)
        save_user_data(data)
    return True


@_serialized
def update_course(course_id: int, **fields) -> dict:
    """修改手动课程，或为导入和演示课程记录覆盖字段。"""
    data = load_user_data()
    # 先检查是否在 extra_courses 中
    extra = data.setdefault("extra_courses", [])
    for c in extra:
        if c["id"] == course_id:
            for k, v in fields.items():
                c[k] = v
            save_user_data(data)
            return c
    # 否则记录基线课程的覆盖字段
    updates = data.setdefault("course_updates", {})
    cid_str = str(course_id)
    updates.setdefault(cid_str, {}).update(fields)
    save_user_data(data)
    return updates[cid_str]


def get_extra_courses() -> list[dict]:
    """获取用户新增的课程列表。"""
    data = load_user_data()
    return data.get("extra_courses", [])


def get_deleted_course_ids() -> list[int]:
    """获取已删除的 mock 课程 ID 列表。"""
    data = load_user_data()
    return data.get("deleted_course_ids", [])


def get_course_updates() -> dict:
    """获取课程修改记录 {course_id_str: {field: value}}。"""
    data = load_user_data()
    return data.get("course_updates", {})


# ========== 预算相关操作 ==========

def set_budget(amount: float):
    """设置月预算金额。"""
    from modules.finance import local_today, set_monthly_budget

    set_monthly_budget(local_today(), amount)


def get_budget() -> float | None:
    """获取月预算金额，None 表示未设置。"""
    data = load_user_data()
    month = datetime.now(CAMPUS_TZ).strftime("%Y-%m")
    if month in data["monthly_budgets"]:
        return data["monthly_budgets"][month] / 100 or None
    return data.get("monthly_budget")


# ========== 旅行计划相关操作 ==========

@_serialized
def update_travel(*, create: bool = False, **fields):
    """修改旅行资料，或在同一次写入中清空旧行程和清单勾选。"""
    data = load_user_data()
    overrides = data.setdefault("travel_overrides", {})
    overrides.update(fields)
    if create:
        data["extra_itinerary"] = []
        data["deleted_itinerary_idxs"] = list(range(8))  # 隐藏全部种子行程
        data["itinerary_updates"] = {}
        data["packing_checked"] = []
    save_user_data(data)


def get_travel_overrides() -> dict:
    """获取旅行计划顶层字段覆盖。"""
    data = load_user_data()
    return data.get("travel_overrides", {})


@_serialized
def add_itinerary_item(time: str, activity: str, location: str,
                       cost: float = 0, icon: str = "📍") -> dict:
    """新增一个行程站点。"""
    data = load_user_data()
    extra = data.setdefault("extra_itinerary", [])
    item = {
        "time": time,
        "activity": activity,
        "location": location,
        "cost": cost,
        "icon": icon,
    }
    extra.append(item)
    save_user_data(data)
    return item


@_serialized
def delete_itinerary_item(index: int):
    """删除一个行程站点（索引从 0 开始，指 mock 行程列表的索引）。"""
    data = load_user_data()
    deleted = data.setdefault("deleted_itinerary_idxs", [])
    if index not in deleted:
        deleted.append(index)
    save_user_data(data)


@_serialized
def update_itinerary_item(index: int, **fields):
    """修改一个行程站点的字段。"""
    data = load_user_data()
    updates = data.setdefault("itinerary_updates", {})
    idx_str = str(index)
    updates.setdefault(idx_str, {}).update(fields)
    save_user_data(data)


def get_extra_itinerary() -> list[dict]:
    """获取用户新增的行程站点列表。"""
    data = load_user_data()
    return data.get("extra_itinerary", [])


def get_deleted_itinerary_idxs() -> list[int]:
    """获取已删除的行程站点索引列表。"""
    data = load_user_data()
    return data.get("deleted_itinerary_idxs", [])


def get_itinerary_updates() -> dict:
    """获取行程站点修改记录 {idx_str: {field: value}}。"""
    data = load_user_data()
    return data.get("itinerary_updates", {})


@_serialized
def delete_travel_plan():
    """标记整个旅行计划为已删除。"""
    data = load_user_data()
    overrides = data.setdefault("travel_overrides", {})
    overrides["deleted"] = True
    save_user_data(data)


def category_icon(category: str) -> str:
    """根据消费类别返回对应图标。"""
    icons = {
        "餐饮": "🍜",
        "交通": "🚇",
        "购物": "🛒",
        "学习用品": "📚",
        "娱乐": "🎬",
        "其他": "💳",
    }
    return icons.get(category, "💳")


# ========== 主动关怀事件（R3）==========

def list_proactive_events() -> list[dict]:
    """返回所有主动关怀事件（含历史 + 已读）。按 created_at 倒序。"""
    return proactive_snapshot()[0]


def proactive_snapshot() -> tuple[list[dict], list[str]]:
    data = load_user_data()
    rows = [row for row in data["proactive_events"] if isinstance(row, dict)]
    return sorted(rows, key=lambda row: row.get("created_at") or "", reverse=True), data["proactive_read_keys"]


def get_proactive_read_keys() -> list[str]:
    """用户已标记为已读的 dedupe_key 列表。"""
    data = load_user_data()
    return data.get("proactive_read_keys", []) or []


@_serialized
def merge_proactive_scan(candidates: list[dict], now: datetime, window: timedelta) -> list[dict]:
    """Refresh alert content without extending the original notification window."""
    if not candidates:
        return []
    data = load_user_data()
    rows = data["proactive_events"]
    positions = {row.get("dedupe_key"): index for index, row in enumerate(rows) if isinstance(row, dict)}
    changed = False
    emitted = []
    for candidate in candidates:
        key = candidate.get("dedupe_key")
        if not key:
            continue
        index = positions.get(key)
        previous = rows[index] if index is not None else {}
        original = previous.get("created_at", "")
        try:
            age = now.timestamp() - datetime.fromisoformat(original).timestamp()
            recent = age < window.total_seconds()
        except (ValueError, TypeError, OverflowError, OSError):
            recent = False
        updated = {**candidate, "created_at": original if recent else now.isoformat(timespec="seconds")}
        if not recent:
            emitted.append(updated)
        if updated == previous:
            continue
        if index is None:
            positions[key] = len(rows)
            rows.append(updated)
        else:
            rows[index] = updated
        changed = True
    if changed:
        save_user_data(data)
    return emitted


@_serialized
def upsert_proactive_event(event: dict) -> None:
    """按 dedupe_key upsert 事件。已存在则更新 created_at 与字段；不存在则追加。"""
    key = event.get("dedupe_key")
    if not key:
        return
    data = load_user_data()
    events = data.setdefault("proactive_events", [])
    for i, e in enumerate(events):
        if e.get("dedupe_key") == key:
            events[i] = dict(event)
            save_user_data(data)
            return
    events.append(dict(event))
    save_user_data(data)


@_serialized
def mark_proactive_read(dedupe_key: str) -> None:
    """把 dedupe_key 标记为已读（去重加入 proactive_read_keys）。"""
    if not dedupe_key:
        return
    data = load_user_data()
    read_keys = data.setdefault("proactive_read_keys", [])
    if dedupe_key not in read_keys:
        read_keys.append(dedupe_key)
        save_user_data(data)
