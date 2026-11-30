"""
UniLife OS — 主动关怀规则库（R3 新增）

每条规则对应一个 check_* 函数，返回 list[ProactiveEvent]（空 list 表示无事件）。

- check_budget_risk:       预算使用超过 80%
- check_todo_due:          未完成待办 24h 内到期（每条一个事件）
- check_exam_near:         未来 7 天内考试（每场一个事件）
- check_sleep_short:       连续 3 天睡眠 < 7h
- check_exercise_missing:  连续 3 天未达到日运动目标
- check_travel_packing:    旅行 ≤ 3 天但必带清单未勾选
- check_opportunity_near:  个人机会日历有今天或明天的节点

规则尽量独立、纯读：只查 mock_data / persistence，不写回。产出事件由 engine 负责去重和
写入。所有规则异常由 engine 吞掉，不会炸主流程。
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable

from modules.schedule_import import CAMPUS_TZ
from proactive.events import ProactiveEvent


# ---------------------------------------------------------------------------
# 规则
# ---------------------------------------------------------------------------

def check_budget_risk(*, data=None) -> list[ProactiveEvent]:
    """预算使用率 > 80% → 高严重度事件。dedupe_key 按年月。"""
    from modules.mock_data import get_finance  # 延迟导入避免循环
    finance = get_finance(data=data)
    usage = finance.get("budget_usage_pct", 0)
    if usage <= 80:
        return []
    remaining = finance["remaining"]
    status = f"超出 ¥{-remaining:,.2f}" if remaining < 0 else f"剩余 ¥{remaining:,.2f}"
    return [ProactiveEvent(
        event_type="budget_risk",
        severity="high",
        title="预算告急",
        reason=f"本月预算已用 {usage}%，{status}。",
        suggested_action="在财务账本查看分类预算和当月流水。",
        dedupe_key=f"budget_risk:{finance['month']}",
    )]


def check_todo_due(*, data=None) -> list[ProactiveEvent]:
    """未完成待办中，deadline 在今天~明天之间的每条产生一个事件。"""
    from modules.mock_data import get_todos
    today = datetime.now(CAMPUS_TZ).date()
    horizon = today + timedelta(days=1)  # 24h 窗口（今天 + 明天）
    events = []
    for t in get_todos(data=data):
        if t.get("done"):
            continue
        try:
            deadline = datetime.strptime(t["deadline"], "%Y-%m-%d").date()
        except (KeyError, ValueError):
            continue
        if deadline < today or deadline > horizon:
            continue
        days_left = (deadline - today).days
        when = "今天" if days_left == 0 else "明天"
        events.append(ProactiveEvent(
            event_type="todo_due",
            severity="high" if "紧急" in t.get("priority", "") or days_left == 0 else "medium",
            title="待办到期",
            reason=f"{when}截止：{t.get('task', '(未命名)')}（{t.get('priority', '')}）。",
            suggested_action="在侧栏的「待办事项」核对截止时间，完成后勾选。",
            dedupe_key=f"todo_due:{t['id']}",
        ))
    return events


def check_exam_near(*, data=None) -> list[ProactiveEvent]:
    """未来 7 天内考试每场一个事件。"""
    from modules.mock_data import get_upcoming_exams
    events = []
    for exam in get_upcoming_exams():
        days_left = exam.get("days_left", -1)
        if not 0 <= days_left <= 7:
            continue
        events.append(ProactiveEvent(
            event_type="exam_near",
            severity="high" if days_left <= 3 else "medium",
            title=f"{exam['course']} 考试临近",
            reason=(
                f"{exam['course']}（{exam.get('type', '考试')}）还有 {days_left} 天，"
                f"地点 {exam.get('location', '未知')}。"
            ),
            suggested_action="列出复习大纲 + 每天安排一块 2h 的学习时间块。",
            dedupe_key=f"exam_near:{exam['course']}",
        ))
    return events


def check_sleep_short(*, data=None) -> list[ProactiveEvent]:
    """连续 3 天睡眠 < 7h（看 history 最近 3 天，不含今日）。"""
    from modules.mock_data import get_health
    history = get_health(data=data).get("history", [])
    # 过滤掉今日，取最近 3 天历史
    today = datetime.now(CAMPUS_TZ).date()
    previous = {(today - timedelta(days=offset)).isoformat() for offset in range(1, 4)}
    past = [h for h in history if h.get("date") in previous]
    if len(past) < 3:
        return []
    if not all(h.get("sleep") is not None and h["sleep"] < 7 for h in past):
        return []
    avg = sum(h["sleep"] for h in past) / 3
    return [ProactiveEvent(
        event_type="sleep_short",
        severity="medium",
        title="睡眠不足",
        reason=f"过去 3 天平均睡眠 {avg:.1f} 小时，低于 7 小时基线。",
        suggested_action="今晚 23:00 前放下手机；把明早课程前的早起时间往后推 15 分钟。",
        dedupe_key="sleep_short",
    )]


def check_exercise_missing(*, data=None) -> list[ProactiveEvent]:
    """连续 3 天未达到日运动目标（按每日步数目标判断，包含今日）。"""
    from modules.mock_data import get_health
    health = get_health(data=data)
    miss_streak = health.get("exercise_target_miss_streak", 0)
    if miss_streak < 3:
        return []
    remaining_steps = max(health["step_goal"] - health["today_steps"], 0)
    return [ProactiveEvent(
        event_type="exercise_missing",
        severity="medium",
        title="运动未达标",
        reason=f"你已经连续 {miss_streak} 天没有达到日运动目标，今天还差 {remaining_steps} 步。",
        suggested_action="今晚去操场走 20 分钟，或者饭后绕校园散一圈，把今天的步数先补到目标线附近。",
        dedupe_key="exercise_missing",
    )]


def check_travel_packing(*, data=None) -> list[ProactiveEvent]:
    """旅行 ≤ 3 天且必带清单未全部勾选。"""
    from modules.mock_data import get_travel_plan
    from modules.persistence import get_packing_checked
    travel = get_travel_plan(data=data)
    if not travel:
        return []
    try:
        trip_date = datetime.strptime(travel["date"], "%Y-%m-%d").date()
    except (KeyError, ValueError):
        return []
    days_left = (trip_date - datetime.now(CAMPUS_TZ).date()).days
    if not 0 <= days_left <= 3:
        return []
    packing = travel.get("packing_list", [])
    checked = set(get_packing_checked() if data is None else data["packing_checked"])
    unchecked = [p for p in packing if p not in checked]
    if not unchecked:
        return []
    trip_name = travel.get("trip_name", "旅行")
    return [ProactiveEvent(
        event_type="travel_packing",
        severity="high" if days_left <= 1 else "medium",
        title="旅行清单未备齐",
        reason=(
            f"{trip_name} 还有 {days_left} 天出发，但「"
            f"{'、'.join(unchecked[:3])}{'…' if len(unchecked) > 3 else ''}"
            f"」还没勾选。"
        ),
        suggested_action="今晚花 10 分钟把清单物品一项项打钩，确认确实已装进包里。",
        dedupe_key=f"travel_packing:{trip_name}",
    )]


def check_opportunity_near(*, data=None) -> list[ProactiveEvent]:
    from modules.opportunities import days_until, saved_reminders, time_label

    now = datetime.now(CAMPUS_TZ)
    events = []
    for item in saved_reminders(data=data):
        if review := item.get("review"):
            published = item["when"] is None and review["status"] == "changed"
            event = ProactiveEvent(
                event_type="opportunity_near", severity="medium" if published else "high",
                title="关注事项公布日期" if published else "机会日历发现变更",
                reason=f"{item['title']} 有新日期，等待你核对。" if published else f"{item['title']} 的公开通知有变更，等待你核对。",
                suggested_action="打开「机会日历 → 我的日历」确认原文。",
                dedupe_key=f"opportunity_review:{item['uid']}:{item.get('sequence', 0)}:{review['status']}:{review['when']}",
            )
        elif (remaining := days_until(item, now)) is not None and 0 <= remaining <= 1:
            event = ProactiveEvent(
                event_type="opportunity_near", severity="medium", title="机会日历有临近提醒",
                reason=f"{item['title']} · {time_label(item)}",
                suggested_action="打开「机会日历 → 我的日历」查看来源。",
                dedupe_key=f"opportunity_near:{item.get('sequence', 0)}:{item['uid']}",
            )
        else:
            continue
        events.append(event)
    return events


# ---------------------------------------------------------------------------
# 规则注册表
# ---------------------------------------------------------------------------

RULES_BY_EVENT_TYPE: dict[str, Callable[..., list[ProactiveEvent]]] = {
    "budget_risk": check_budget_risk,
    "todo_due": check_todo_due,
    "exam_near": check_exam_near,
    "sleep_short": check_sleep_short,
    "exercise_missing": check_exercise_missing,
    "travel_packing": check_travel_packing,
    "opportunity_near": check_opportunity_near,
}
ALL_RULES = list(RULES_BY_EVENT_TYPE.values())
