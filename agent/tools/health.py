"""agent.tools.health — 健康相关工具（7 个）。

工具清单：query_health / record_water / record_exercise / record_mood /
         record_steps / record_sleep / set_exercise_goal
"""
from __future__ import annotations


from modules.mock_data import get_health
from modules.fitness import save_workout
from modules.persistence import (
    increment_water, log_exercise, log_mood, log_steps, log_sleep,
    set_exercise_goal as persist_set_exercise_goal,
)

from agent.tools._validators import (
    validate_steps, validate_sleep_hours, validate_exercise_goal,
)
from agent.schemas import Permission, general_tool


def _exec_query_health(args: dict) -> str:
    health = get_health()
    steps = f"{health['today_steps']:,} 步" if health["today_steps"] is not None else "未记录"
    sleep = f"{health['sleep_hours']:g} 小时" if health["sleep_hours"] is not None else "未记录"
    distance = f"{health['week_distance_km']:g} 公里" if health["week_distance_km"] is not None else "未记录"
    lines = [
        "演示健康数据：" if health["demo"] else "今日健康记录：",
        f"- 步数：{steps} · 目标 {health['step_goal']:,} 步",
        f"- 睡眠：{sleep}" + (f"（{health['sleep_quality']}）" if health["sleep_quality"] else ""),
        f"- 已记录饮水：{health['water_cups']} 杯",
        f"- 本周活动 {health['exercise_this_week']}/{health['exercise_goal']} 天",
        f"- 本周详细训练 {len(health['week_workouts'])} 次 · {health['week_minutes']} 分钟 · 距离 {distance}",
        f"- 最近活动：{health['last_exercise'] or '未记录'}",
        f"- 心情：{health['mood'] or '未记录'}",
        f"- 连续记录：{health['checkin_streak']} 天",
    ]
    if health["exercise_minutes_goal"]:
        lines.append(f"- 每周训练时长目标：{health['exercise_minutes_goal']} 分钟。")
    return "\n".join(lines)


def _exec_record_water(args: dict) -> str:
    total = increment_water()
    return f"已记录喝水！今天累计喝了 {total} 杯水。"


def _exec_record_exercise(args: dict) -> str:
    if args:
        try:
            workout = save_workout(args.get("sport"), args.get("minutes"), day=args.get("date"),
                                   distance_km=args.get("distance_km"), note=args.get("note", ""))
        except ValueError as exc:
            return str(exc)
        distance = f"，{workout['distance_km']:g} 公里" if workout["distance_km"] else ""
        return f"已记录 {workout['date']} 的{workout['sport']}训练：{workout['minutes']} 分钟{distance}。"
    is_new = log_exercise()
    if is_new:
        return "运动打卡成功！今天的运动已记录。"
    return "今天已经打过卡了，不用重复打卡哦~"


def _exec_record_mood(args: dict) -> str:
    mood = args["mood"]
    log_mood(mood)
    return f"已记录心情：{mood}"


def _exec_record_steps(args: dict) -> str:
    steps = args["steps"]
    if (err := validate_steps(steps)):
        return err
    steps = int(steps)
    log_steps(steps)
    return f"已记录今日步数：{steps:,} 步。"


def _exec_record_sleep(args: dict) -> str:
    hours = args["hours"]
    if (err := validate_sleep_hours(hours)):
        return err
    quality = args.get("quality", "一般")
    log_sleep(hours, quality)
    return f"已记录睡眠：{hours} 小时，质量「{quality}」。"


def _exec_set_exercise_goal(args: dict) -> str:
    goal = args["goal"]
    if (err := validate_exercise_goal(goal)):
        return err
    persist_set_exercise_goal(goal)
    return f"已将每周运动目标设置为 {goal} 天。"


TOOLS = (
    general_tool(
        'query_health',
        '查询今日健康数据，包括步数、睡眠、喝水、运动、心情等。',
        title='查询健康数据', permission=Permission.WRITE_REVERSIBLE,
        handler=_exec_query_health,
    ),
    general_tool(
        'record_water',
        "记录喝水，每次调用喝水杯数 +1。用户说'喝了一杯水'、'记一下喝水'时调用。",
        title='记录喝水', permission=Permission.WRITE_REVERSIBLE,
        handler=_exec_record_water,
    ),
    general_tool(
        'record_exercise',
        '记录训练。知道项目与时长时填写详情，只说已运动时可以仅打卡。',
        {
            'sport': {'type': 'string', 'description': '运动项目，例如跑步'},
            'minutes': {'type': 'integer', 'description': '训练时长（分钟）'},
            'distance_km': {'type': 'number', 'description': '可选距离（公里）'},
            'date': {'type': 'string', 'description': '可选训练日期 YYYY-MM-DD'},
            'note': {'type': 'string', 'description': '可选备注'},
        },
        title='运动打卡', permission=Permission.WRITE_REVERSIBLE,
        handler=_exec_record_exercise,
    ),
    general_tool(
        'record_mood',
        "记录用户心情。用户表达情绪如'我今天很开心'、'有点烦'时调用。",
        {
            'mood': {'type': 'string', 'description': "用户的心情描述，如 '😊 开心'、'😐 一般'、'😢 难过'"},
        },
        required=['mood'],
        title='记录心情', permission=Permission.WRITE_REVERSIBLE,
        handler=_exec_record_mood,
    ),
    general_tool(
        'record_steps',
        "记录今日步数。用户说'今天走了8000步'、'步数6000'时调用。",
        {
            'steps': {'type': 'integer', 'description': '今日步数'},
        },
        required=['steps'],
        title='记录步数', permission=Permission.WRITE_REVERSIBLE,
        handler=_exec_record_steps,
    ),
    general_tool(
        'record_sleep',
        "记录昨晚睡眠情况。用户说'昨晚睡了7小时'、'睡眠8小时质量不错'时调用。",
        {
            'hours': {'type': 'number', 'description': '睡眠时长（小时），如 7.5'},
            'quality': {'type': 'string', 'description': '睡眠质量', 'enum': ['很好', '良好', '一般', '较差', '很差']},
        },
        required=['hours'],
        title='记录睡眠', permission=Permission.WRITE_REVERSIBLE,
        handler=_exec_record_sleep,
    ),
    general_tool(
        'set_exercise_goal',
        '设置每周活动天数目标。',
        {
            'goal': {'type': 'integer', 'description': '每周活动目标天数，1–7 天', 'enum': [1, 2, 3, 4, 5, 6, 7]},
        },
        required=['goal'],
        title='设置运动目标', permission=Permission.WRITE_REVERSIBLE,
        handler=_exec_set_exercise_goal,
    ),
)
