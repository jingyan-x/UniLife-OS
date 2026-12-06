"""Tool contracts for group availability, one-off class changes and arrival estimates."""
from dataclasses import asdict
from datetime import date, timedelta

from agent.schemas import Permission, tool
from modules.campus_planning import (
    BUSY, CAMPUSES, SLOT_FORMAT, WALK_SPANS, estimated_walk, next_course, plan_arrival,
    propose_poll, read_invitation, slot_availability, tally_replies,
)
from modules.course_changes import campus_time, find_occurrences, preview_course_change

TEXT = {"type": "string"}
INT = {"type": "integer"}
NUMBER = {"type": "number"}
GROUP, COURSE = "约时间", "调课与赶路"


def iso_day(value: str) -> date:
    try:
        day = date.fromisoformat(value)
        if value == day.isoformat() and 2000 <= day.year <= 2100:
            return day
    except (TypeError, ValueError):
        pass
    raise ValueError("日期须为 YYYY-MM-DD。")


def group_status(task: dict, courses=None) -> dict:
    if not (active := task.get("invitation")):
        raise ValueError("请先确认一份邀约。")
    poll = read_invitation(active["code"])
    total, counts, _ = tally_replies(poll, active["replies"])
    availability = poll_availability(poll, active["travel_buffer"], courses)
    required = active["invitees"]
    rows = []
    for index, (start, (yes, maybe, no), (local, _)) in enumerate(zip(poll.starts, counts, availability), 1):
        answered = total == required and yes == required
        rows.append({"slot": index, "start": start.strftime(SLOT_FORMAT), "yes": yes, "maybe": maybe, "no": no,
                     "organizer": local, "all_invitees_available": answered})
    return {"title": poll.title, "received": total, "required": required, "remaining": max(0, required - total),
            "minutes": poll.minutes, "slots": rows}


def poll_availability(poll, buffer, courses=None):
    gap = timedelta(minutes=buffer)
    duration = timedelta(minutes=poll.minutes)
    return slot_availability([(start - gap, start + duration + gap) for start in poll.starts], courses)


def meeting_details(task: dict, slot: int, now, courses=None) -> dict:
    votes = group_status(task, courses)
    row = next((row for row in votes["slots"] if row["slot"] == slot), None)
    if (not row or not row["all_invitees_available"] or row["organizer"] == BUSY
            or campus_time(row["start"]) <= now):
        raise ValueError("请选择未来且所有应到组员均明确可来的时段，发起人的课表不能冲突。")
    return {"title": votes["title"], "slot": slot, "start": row["start"], "minutes": votes["minutes"],
            "organizer": row["organizer"], "invitation": task["invitation"]["code"]}


def _query_group_votes(_args, turn):
    return group_status(turn.task)


def _draft_meeting(args, turn):
    return turn.stage("meeting", meeting_details(turn.task, args["slot"], turn.now))


def _draft_invitation(args, turn):
    if not 1 <= args["invitees"] <= 20:
        raise ValueError("请输入 1–20 位需要回填的其他组员。")
    buffer = args.get("travel_buffer", 10)
    poll = propose_poll(args["title"], args["minutes"], iso_day(args["first"]), iso_day(args["last"]),
                        args["from_hour"], args["to_hour"], turn.now, buffer)
    return turn.stage("invitation", {"code": poll.invitation(), "invitees": args["invitees"],
                                     "title": poll.title, "minutes": poll.minutes, "travel_buffer": buffer,
                                     "slots": [start.strftime(SLOT_FORMAT) for start in poll.starts]})


def _query_course_occurrences(args, _turn):
    return {"date": args["date"], "courses": find_occurrences(iso_day(args["date"]))[:20]}


def _query_arrival(args, turn):
    result = _arrival(args, turn.now)
    turn.task["result"] = result
    return result


def _draft_course_change(args, turn):
    quote = args["evidence"].strip()
    if not quote or len(quote) > 500 or not any(
        quote in line for line in [turn.prompt, *(entry["content"] for entry in turn.task["dialogue"] if entry["role"] == "user")]
    ):
        raise ValueError("evidence 须逐字引用用户贴出的原通知，最长 500 字。")
    notice_group, own_group = args.get("notice_group", "").strip(), args.get("student_group", "").strip()
    if notice_group and not own_group:
        raise ValueError("通知限定组别，需要用户告诉你本人所属组。")
    if notice_group and notice_group.casefold() != own_group.casefold():
        return {"status": "not_applicable", "notice_group": notice_group, "student_group": own_group}
    move = preview_course_change(args["course_id"], iso_day(args["old_date"]), campus_time(args["new_start"]),
                                 args["minutes"], args["location"])
    return turn.stage("course", {"move": move, "evidence": quote, "group": notice_group})


def _arrival(args: dict, now) -> dict:
    start = campus_time(args["start"]) if args.get("start") else now
    course = None
    if args.get("deadline"):
        stop = campus_time(args["deadline"])
    else:
        course = next_course(start)
        if not course:
            raise ValueError("课表没有能识别的下一节课时钟，请给出最晚到达时间。")
        stop = course[1]
    if stop < start:
        raise ValueError("到达截止不能早于出发时间。")
    activity, buffer = args.get("activity", 0), args.get("buffer", 5)
    if not 0 <= activity <= 360 or not 0 <= buffer <= 180:
        raise ValueError("办事与预留时长超出可计算范围。")
    if (measured := args.get("measured_minutes")) is not None:
        if not 0 <= measured <= 480:
            raise ValueError("实测交通总时长须为 0–480 分钟。")
        walk, basis, link = (measured, measured), "实测或用户提供的交通时间", ""
    else:
        campus = args.get("campus")
        if campus in CAMPUSES:
            area, label, link = CAMPUSES[campus]
            basis = f"{campus} · {label} · {area:.2f} 万平方米"
        elif (area := args.get("area")) is not None:
            basis, link = f"用户提供校区面积 {area:g} 万平方米", ""
        else:
            raise ValueError("需要确认校区、校区占地面积，或提供实测交通时间。")
        span = args.get("span", "穿过部分校区")
        walk = estimated_walk(area, span, 75, 2 if args.get("round_trip") else 1)
        basis += f" · {span} · 75 米/分钟"
    result = {key: value.strftime(SLOT_FORMAT) if hasattr(value, "strftime") else value
              for key, value in asdict(plan_arrival(start, stop, walk, activity, buffer)).items()}
    return {"kind": "arrival", **result, "walk": list(walk), "deadline": stop.strftime(SLOT_FORMAT),
            "course": course[0] if course else "", "basis": basis, "source": link, "activity": activity, "buffer": buffer}


TOOLS = (
    tool("draft_invitation", "找发起人的课表空档并生成待确认的邀约。invitees 只数其他组员。",
         {"title": TEXT, "minutes": INT, "first": TEXT, "last": TEXT, "from_hour": INT,
          "to_hour": INT, "invitees": INT, "travel_buffer": INT},
         ("title", "minutes", "first", "last", "from_hour", "to_hour", "invitees"),
         title="草拟邀约", scope=GROUP, permission=Permission.WRITE_REVERSIBLE, handler=_draft_invitation),
    tool("query_group_votes", "查看已发送的回填数量、各时段状态和全员可用的候选。",
         title="查询组会回填", scope=GROUP, permission=Permission.READ_ONLY, handler=_query_group_votes),
    tool("draft_meeting", "从全员均可参加的候选中选择 slot（从 1 开始），供用户确认导出日历。",
         {"slot": INT}, ("slot",),
         title="草拟会面", scope=GROUP, permission=Permission.WRITE_REVERSIBLE, handler=_draft_meeting),
    tool("query_course_occurrences", "查询指定日期的课次，date 使用 YYYY-MM-DD。", {"date": TEXT}, ("date",),
         title="查询指定日期课次", scope=COURSE, permission=Permission.READ_ONLY, handler=_query_course_occurrences),
    tool("query_arrival", "核算赶路。指定 deadline，或默认查下一节课。跨校区请给实际交通总分钟。"
         "本校区步行用 campus（名称见上下文）或 area（万平方米），span 见上下文。",
         {"start": TEXT, "deadline": TEXT, "campus": TEXT, "area": NUMBER, "span": TEXT, "measured_minutes": INT,
          "activity": INT, "buffer": INT, "round_trip": {"type": "boolean"}},
         title="试算赶路", scope=COURSE, permission=Permission.WRITE_REVERSIBLE, handler=_query_arrival),
    tool("draft_course_change", "用唯一旧课次 ID 草拟单次调课。evidence 须原样引用用户给出的通知。"
         "通知限定组别时填 notice_group，并向用户获取 student_group，两个值不要猜测。",
         {"course_id": INT, "old_date": TEXT, "new_start": TEXT, "minutes": INT, "location": TEXT, "evidence": TEXT,
          "notice_group": TEXT, "student_group": TEXT},
         ("course_id", "old_date", "new_start", "minutes", "location", "evidence"),
         title="草拟单次调课", scope=COURSE, permission=Permission.WRITE_REVERSIBLE, handler=_draft_course_change),
)
