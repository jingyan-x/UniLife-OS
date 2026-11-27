from datetime import datetime, timedelta
from pathlib import Path

from streamlit.testing.v1 import AppTest

from modules.campus_planning import (
    AVAILABLE, BUSY, CAMPUSES, MAYBE, estimated_walk, make_poll, next_course, plan_arrival, read_invitation,
    suggest_availability, tally_replies,
)
from modules.persistence import import_courses
from modules.schedule_import import CAMPUS_TZ


def test_group_poll_uses_week_slots_and_exchanges_votes_only(tmp_data_file):
    import_courses([
        {"weekday": "周五", "time": "10:00-11:00", "course": "本地实验课", "type": "实验",
         "location": "本地教室", "teacher": "", "term_start": "2026-11-23", "weeks": [1]},
        {"weekday": "周六", "time": "第1-2节", "course": "节次课", "type": "实验", "location": "", "teacher": ""},
    ], source="验收课表")
    poll = make_poll("报告讨论", 45, ["2026-11-27 09:15", "2026-11-27 10:00", "2026-11-28 09:00"])
    received = read_invitation(poll.invitation())
    assert received == poll
    assert [status for status, _ in suggest_availability(received)] == [AVAILABLE, BUSY, MAYBE]

    early = received.reply((AVAILABLE, BUSY, MAYBE), "fixture-member-one")
    revised = received.reply((AVAILABLE, MAYBE, AVAILABLE), "fixture-member-one")
    other = received.reply((AVAILABLE, BUSY, AVAILABLE), "fixture-member-two")
    foreign = make_poll("另一个活动", 45, ["2026-11-27 09:15", "2026-11-27 10:00", "2026-11-28 09:00"])
    wrong = foreign.reply((AVAILABLE, BUSY, AVAILABLE), "fixture-member-three")
    count, counts, invalid = tally_replies(poll, [early, wrong, revised, other])
    assert (count, counts, invalid) == (2, [(2, 0, 0), (0, 1, 1), (2, 0, 0)], [2])


def test_next_course_preserves_dated_and_term_courses_across_weeks(tmp_data_file):
    import_courses([
        {"weekday": "周日", "time": "08:00-09:00", "course": "当天已结束的课", "date": "2026-11-29"},
        {"weekday": "周一", "time": "08:00-09:00", "course": "第一周已结束的课",
         "term_start": "2026-11-23", "weeks": [1]},
        {"weekday": "周一", "time": "09:00-10:00", "course": "第二周的课",
         "term_start": "2026-11-23", "weeks": [2]},
        {"weekday": "周一", "time": "10:00-11:00", "course": "同天晚一点的课", "date": "2026-11-30"},
    ], source="验收课表")

    sunday = datetime(2026, 11, 29, 10, tzinfo=CAMPUS_TZ)
    monday = datetime(2026, 11, 30, 9, tzinfo=CAMPUS_TZ)
    assert next_course(sunday) == ("第二周的课", monday)
    assert next_course(monday) == ("同天晚一点的课", monday + timedelta(hours=1))


def test_area_changes_arrival_decision_and_supports_measured_trips():
    main, pearl = [profile[0] for profile in CAMPUSES.values()]
    walking_main = estimated_walk(main, "横跨校区", 75, 1)
    walking_pearl = estimated_walk(pearl, "横跨校区", 75, 1)
    assert walking_main[1] > walking_pearl[1]
    start = datetime(2026, 11, 27, 13, 0, tzinfo=CAMPUS_TZ)
    deadline = start + timedelta(minutes=20)
    staying = plan_arrival(start, deadline, walking_pearl, activity=8, buffer=3)
    crossing = plan_arrival(start, deadline, walking_main, activity=8, buffer=3)
    assert staying.status == "按估算赶得上"
    assert crossing.status == "时间偏紧"
    assert staying.latest_departure > crossing.latest_departure
    assert plan_arrival(start, deadline, (18, 18), activity=8, buffer=3).status == "按估算赶不上"


def test_dashboard_delivers_invitation_and_arrival_result(tmp_data_file):
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
    next(w for w in app.text_input if w.label == "活动名称").set_value("验收小组")
    next(w for w in app.text_area if w.label == "候选开始时间（北京时间）").set_value("2026-11-28 14:30\n2026-11-29 16:00")
    next(w for w in app.button if w.label == "生成邀约码").click().run()
    assert not app.exception, app.exception
    app_code = next(entry.value for entry in app.code if entry.value.startswith("UL1."))
    assert read_invitation(app_code).title == "验收小组"
    next(w for w in app.text_input if w.label == "粘贴邀约码").set_value(app_code).run()
    next(w for w in app.button if w.label == "生成回填码").click().run()
    reply = next(entry.value for entry in app.code if entry.value.startswith("UR1."))
    next(w for w in app.text_area if w.label == "回填码（每行一个）").set_value(reply).run()
    assert any("已收到 1 份回填" in entry.value for entry in app.caption)
    next(w for w in app.button if w.label == "看看赶不赶得上").click().run()
    assert not app.exception, app.exception
    assert any(entry.value == "按估算赶得上" for entry in app.success)
