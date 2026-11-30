"""Source-backed opportunities and the personal reminder calendar."""
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from typing import NamedTuple
from urllib.parse import urlsplit

from icalendar import Alarm, Calendar, Event

from modules.persistence import edit_user_data, load_user_data
from modules.schedule_import import CAMPUS_TZ

CATEGORIES = ("赛事", "语言考试", "学术会议", "期刊征稿", "校内通知")
TOPICS = ("计算机与软件", "人工智能与数据", "数学建模", "电子与通信", "语言与升学", "生命科学")


class Opportunity(NamedTuple):
    category: str
    title: str
    when: str | None
    detail: str
    source: str
    topics: tuple[str, ...]
    followable: bool = False


# Each date is tied to the linked edition, track and milestone. Offsets preserve official time zones.
OPPORTUNITIES = (
    Opportunity("赛事", "第十八届蓝桥杯软件赛、电子赛报名截止", "2026-12-18T14:00+08:00",
     "由学校组织报名，需要指导教师。校内收件截止和学校竞赛认定请查本校通知。",
     "https://dasai.lanqiao.cn/pages/v7/dasai/competition/individual_competition.html", TOPICS[:2] + (TOPICS[3],)),
    Opportunity("赛事", "2027 MCM/ICM 队伍报名截止", "2027-01-28T15:00-05:00",
     "COMAP 公告为美国东部标准时间。由指导教师注册并办理队伍报名；认定以本校规定为准。",
     "https://contest.comap.com/undergraduate/contests/mcm/instructions.php", (TOPICS[1], TOPICS[2])),
    Opportunity("赛事", "2027 年全国大学生数学建模竞赛参赛队报名截止", None,
     "关注全国组委会发布的参赛队报名截止时间。校内组队和校内报名请另查学校通知。",
     "https://www.mcm.edu.cn/", (TOPICS[1], TOPICS[2]), followable=True),
    Opportunity("语言考试", "2026 年下半年大学英语四级笔试", "2026-12-12T09:00+08:00",
     "全国笔试时间。报考资格、报名截止与考场请查看本校通知和个人准考证。",
     "https://cet.neea.cn/html1/report/2609/1-1.htm", (TOPICS[4],)),
    Opportunity("语言考试", "2026 年下半年大学英语六级笔试", "2026-12-12T15:00+08:00",
     "全国笔试时间。报考资格、报名截止与考场请查看本校通知和个人准考证。",
     "https://cet.neea.cn/html1/report/2609/1-1.htm", (TOPICS[4],)),
    Opportunity("语言考试", "2026 年下半年四六级笔试准考证开始下载", "2026-12-01T09:00+08:00",
     "适用于已完成笔试报名及缴费的学生。",
     "https://cet.neea.cn/html1/report/2609/1-1.htm", (TOPICS[4],)),
    Opportunity("语言考试", "雅思 IELTS", None, "按考点查询考位，从报名确认或准考证填写自己的日期与时间。",
     "https://www.chinaielts.org/book-ielts", (TOPICS[4],)),
    Opportunity("语言考试", "托福 TOEFL iBT", None, "按城市、考点及考期查询考位，确认场次后再加入个人日历。",
     "https://www.toefl.cn/test-takers/ibt/about/testing-options.html", (TOPICS[4],)),
    Opportunity("学术会议", "ACL 2027 主会 ARR 投稿截止", "2027-01-04T23:59-12:00",
     "官方截止为 1 月 4 日 23:59 AoE。ARR 投稿与向 ACL 提交承诺是不同节点。",
     "https://2027.aclweb.org/calls/main/", TOPICS[:2]),
    Opportunity("学术会议", "CVPR 2027 主会首日", "2027-06-22",
     "主会 6 月 22–24 日在西雅图举行，日期按会场当地时间展示。主会论文截稿已另有安排。",
     "https://cvpr.thecvf.com/Conferences/2027/Dates", TOPICS[:2]),
    Opportunity("学术会议", "ISMB/ECCB 2027 Proceedings 全文截稿", "2027-01-14T23:59-12:00",
     "计算生物学与生物信息学会议。官方时间为 1 月 14 日 23:59 AoE。",
     "https://www.iscb.org/ismbeccb2027/call-for-submissions/proceedings", (TOPICS[1], TOPICS[5])),
    Opportunity("期刊征稿", "IEEE TKDE：Agentic Data Engineering 专刊截稿", "2026-12-28",
     "涉及智能体、数据管理和知识工程。出版社只列日期，具体时刻请核对投稿系统。",
     "https://www.computer.org/digital-library/journals/tk/cfp-agentic-data-engineering", TOPICS[:2]),
    Opportunity("期刊征稿", "IEEE TDSC：Trust, Privacy, and Security in Intelligent and Agentic Systems 专刊截稿", "2027-01-15",
     "涉及智能体可靠性、隐私和安全。出版社只列日期，具体时刻请核对投稿系统。",
     "https://www.computer.org/digital-library/journals/tq/cfp-trust-privacy-security-agentic-systems", TOPICS[:2]),
)


def reminder(title: str, category: str, when: str | None, source: str = "") -> dict:
    title, source = " ".join(title.split()), source.strip()
    if not 1 <= len(title) <= 160 or category not in CATEGORIES:
        raise ValueError("提醒名称需为 1–160 字，且必须选择有效分类。")
    if source:
        url = urlsplit(source)
        if (len(source) > 1000 or any(char.isspace() for char in source) or url.scheme not in ("http", "https")
                or not url.hostname or url.username is not None):
            raise ValueError("来源须为有效的网页地址。")
    if when is None:
        if not source:
            raise ValueError("关注未公布的事项需要提供官方公告网址。")
    else:
        try:
            start = date.fromisoformat(when) if len(when) == 10 else datetime.fromisoformat(when)
            if isinstance(start, datetime):
                if start.utcoffset() is None:
                    raise ValueError
                start = start.astimezone(CAMPUS_TZ)
            when = start.isoformat()
        except (OverflowError, ValueError) as exc:
            raise ValueError("时间须为完整日期，或带时区偏移的完整日期时间。") from exc
    uid = sha256(f"{category}\n{title.casefold()}\n{source}\n{when or ''}".encode()).hexdigest()[:24]
    return {"uid": uid, "title": title, "category": category, "when": when, "source": source}


def start_time(item: dict) -> date | datetime | None:
    when = item["when"]
    if when is None:
        return None
    return date.fromisoformat(when) if len(when) == 10 else datetime.fromisoformat(when)


def time_label(item: dict) -> str:
    start = start_time(item)
    if start is None:
        return "等待官方公布"
    return start.strftime("%Y-%m-%d %H:%M 北京时间") if isinstance(start, datetime) else f"{start} · 全天"


def days_until(item: dict, now: datetime) -> int | None:
    start = start_time(item)
    if start is None:
        return None
    if isinstance(start, datetime):
        if start < now:
            return -1
        start = start.date()
    return (start - now.date()).days


def saved_reminders(*, data: dict | None = None) -> list[dict]:
    return sorted((load_user_data() if data is None else data)["opportunity_calendar"].values(),
                  key=lambda item: (item["when"] is None, item["when"] or item["title"]))


def save_reminders(items: list[dict]) -> None:
    with edit_user_data() as data:
        for item in items:
            record = {
                key: item[key] for key in ("uid", "title", "category", "when", "source")
            }
            if record["when"] is None:
                record["watch"] = True
            data["opportunity_calendar"].setdefault(item["uid"], record)


def saved_topics() -> list[str]:
    return [topic for topic in load_user_data()["opportunity_topics"] if topic in TOPICS]


def save_topics(topics: list[str]) -> None:
    with edit_user_data() as data:
        data["opportunity_topics"] = topics


def remove_reminder(uid: str) -> None:
    with edit_user_data() as data:
        data["opportunity_calendar"].pop(uid, None)


def update_reminder(previous: dict, **changes) -> bool:
    with edit_user_data() as data:
        item = data["opportunity_calendar"].get(previous["uid"])
        if item != previous:
            return False
        item.update(changes)
    return True


def apply_reminder_review(item: dict, review: dict) -> None:
    with edit_user_data() as data:
        saved = data["opportunity_calendar"].get(item["uid"])
        if saved != item:
            raise ValueError("提醒已在其他页面更新，请刷新后再确认。")
        if review["status"] == "cancelled":
            del data["opportunity_calendar"][item["uid"]]
        else:
            if saved["when"] is None:
                remaining = days_until(review, datetime.now(CAMPUS_TZ))
                if remaining is None or remaining < 0:
                    raise ValueError("公布的日期已无法作为未来提醒，请重新复查公告。")
            source = review["source"] or saved["source"]
            if not review["source"] or source != saved["source"]:
                for key in ("checked_at", "checked_hash", "check_note"):
                    saved.pop(key, None)
                if not review["source"]:
                    saved["watch"] = False
            saved.update(when=review["when"], source=source,
                         sequence=saved.get("sequence", 0) + 1)
            saved.pop("review", None)
            if "checked_at" in saved:
                saved["check_note"] = "已确认新的日期。"


def export_calendar(items: list[dict]) -> bytes:
    calendar = Calendar()
    calendar.add("prodid", "-//UniLife OS//Opportunities//CN")
    calendar.add("version", "2.0")
    stamp = datetime.now(timezone.utc)
    for item in items:
        start = start_time(item)
        if start is None:
            continue
        event = Event()
        event.add("uid", f"{item['uid']}@unilife")
        event.add("dtstamp", stamp)
        event.add("sequence", item.get("sequence", 0))
        event.add("dtstart", start.astimezone(timezone.utc) if isinstance(start, datetime) else start)
        event.add("summary", item["title"])
        if item["source"]:
            event.add("url", item["source"])
        alarm = Alarm()
        alarm.add("action", "DISPLAY")
        alarm.add("trigger", timedelta(days=-1))
        alarm.add("description", item["title"])
        event.add_component(alarm)
        calendar.add_component(event)
    return calendar.to_ical()
