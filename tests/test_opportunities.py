from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from icalendar import Calendar
from streamlit.testing.v1 import AppTest

from agent.opportunity_tools import draft_reminders, recheck_public_reminder, should_recheck
from modules.opportunities import apply_reminder_review, export_calendar, reminder, save_reminders, saved_reminders
from modules.schedule_import import CAMPUS_TZ
from proactive.rules import check_opportunity_near


def test_calendar_export_preserves_all_day_aoe_and_reminders(tmp_data_file):
    title = "ACL 2027 主会 ARR 投稿截止"
    url = "https://2027.aclweb.org/calls/main/"
    item = reminder(title, "学术会议", "2027-01-04T23:59-12:00", url)
    assert item["when"] == "2027-01-05T19:59:00+08:00"
    assert reminder(title, "学术会议", "2027-01-05T19:59+08:00", url)["uid"] == item["uid"]
    all_day = reminder("期刊专刊截稿", "期刊征稿", "2027-01-15")
    save_reminders([item, {**item, "evidence": "仅在浏览器草稿显示"}, all_day])
    assert saved_reminders() == [item, all_day]

    events = Calendar.from_ical(export_calendar(saved_reminders())).walk("VEVENT")
    assert events[0].decoded("DTSTART") == datetime(2027, 1, 5, 11, 59, tzinfo=timezone.utc)
    assert str(events[0]["URL"]) == url
    assert events[1].decoded("DTSTART").isoformat() == "2027-01-15"
    assert events[0].walk("VALARM")[0].decoded("TRIGGER") == timedelta(days=-1)


def test_notice_agent_requires_source_evidence_and_waits_for_confirmation(tmp_data_file, monkeypatch):
    day = (datetime.now(CAMPUS_TZ) + timedelta(days=4)).date().isoformat()
    excerpt = f"报名材料须在 {day} 14:00 前提交。"

    def fake_turn(messages, tools, execute, settings):
        assert excerpt in messages[-1]["content"]
        name = tools[0]["function"]["name"]
        args = {"source": 1, "title": "书院比赛材料截止", "category": "赛事", "when": f"{day}T14:00+08:00"}
        assert "原文" in execute(name, {**args, "evidence": "虚构原文"})
        assert "原文编号" in execute(name, {**args, "source": 2, "evidence": excerpt})
        assert "待确认" in execute(name, {**args, "evidence": excerpt})
        return "请先确认校内材料节点。", []

    monkeypatch.setattr("agent.opportunity_tools.chat_agent", fake_turn)
    answer, drafts = draft_reminders([{"label": "书院通知", "text": excerpt}], [], SimpleNamespace())
    assert answer and len(drafts) == 1 and drafts[0]["evidence"] == excerpt
    assert not saved_reminders()


def test_changed_webpage_is_a_draft_then_updates_same_calendar_event(tmp_data_file, monkeypatch):
    old = reminder("蓝桥杯报名截止", "赛事", "2026-12-18T14:00+08:00", "https://example.edu.cn/competition")
    excerpt = "本轮比赛的报名时间调整为 2026-12-21 14:00。"
    source = {"label": "官方报名通知", "text": excerpt, "url": old["source"]}
    save_reminders([old])
    monkeypatch.setattr("agent.opportunity_tools.read_public_notice", lambda _: {
        "label": "原公告", "text": "报名截止时间为 2026-12-18 14:00。", "url": old["source"],
    })
    source["url"] += "/update"

    def mock_search(_topic, *, suffix, domain):
        assert suffix and domain == "example.edu.cn"
        return [source, {"label": "转载", "text": "过期转载", "url": "https://mirror.example/competition"}]

    monkeypatch.setattr("agent.opportunity_tools.search_public", mock_search)
    model_calls = []

    def fake_turn(messages, tools, execute, settings):
        model_calls.append(messages)
        assert "过期转载" not in messages[-1]["content"]
        args = {"source": 2, "evidence": excerpt, "status": "changed", "when": "2026-12-21T14:00+08:00"}
        assert "等待" in execute(tools[0]["function"]["name"], args)
        return "官方已延长报名。", []

    monkeypatch.setattr("agent.opportunity_tools.chat_agent", fake_turn)
    settings = SimpleNamespace()
    assert recheck_public_reminder(old, settings)
    pending, = saved_reminders()
    assert pending["when"] == old["when"]
    assert pending["review"]["evidence"] == excerpt
    assert check_opportunity_near()[0].title == "机会日历发现变更"
    apply_reminder_review(pending, pending["review"])

    saved, = saved_reminders()
    assert saved["uid"] == old["uid"] and saved["sequence"] == 1
    assert saved["when"] == "2026-12-21T14:00:00+08:00" and "review" not in saved
    assert saved["source"] == source["url"] and len(model_calls) == 1
    now = datetime(2026, 11, 30, tzinfo=CAMPUS_TZ)
    assert should_recheck({**saved, "watch": True}, now)
    calendar = Calendar.from_ical(export_calendar([saved])).walk("VEVENT")[0]
    assert str(calendar["UID"]) == f"{old['uid']}@unilife" and calendar["SEQUENCE"] == 1


def test_app_adds_removes_and_shows_near_term_reminders(tmp_data_file):
    today = datetime.now(CAMPUS_TZ).date().isoformat()
    item = reminder("确认考位", "语言考试", today)
    save_reminders([item])
    assert check_opportunity_near()[0].dedupe_key.endswith(item["uid"])
    path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(path)).run()
    assert not app.exception, app.exception
    assert any(tab.label == "我的日历 · 1" for tab in app.tabs)
    app.multiselect(key="opportunity-topics").set_value(["数学建模"]).run()
    assert not app.exception, app.exception
    assert any(item.value == "2027 MCM/ICM 队伍报名截止" for item in app.text)
    assert not any(item.value.startswith("ACL 2027") for item in app.text)
    app.button(key=f"remove-{item['uid']}").click().run()
    assert not app.exception, app.exception
    assert not saved_reminders() and not check_opportunity_near()
    assert AppTest.from_file(str(path)).run().multiselect(key="opportunity-topics").value == ["数学建模"]


def test_app_watches_a_public_notice_and_applies_a_change(tmp_data_file, monkeypatch):
    today = datetime.now(CAMPUS_TZ).date()
    old_day, new_day = (today + timedelta(days=days) for days in (2, 4))
    url = "https://example.edu.cn/competition"
    item = reminder("赛事报名截止", "赛事", str(old_day), url)
    save_reminders([item])
    excerpt = f"报名截止调整为 {new_day}。"
    monkeypatch.setenv("TAVILY_API_KEY", "test-only")
    monkeypatch.setattr("ui.opportunities.active_chat_settings", lambda: SimpleNamespace(api_key="test-only"))
    monkeypatch.setattr("agent.opportunity_tools.read_public_notice", lambda _: {
        "label": "主办方", "url": url, "text": excerpt,
    })
    monkeypatch.setattr("agent.opportunity_tools.search_public", lambda *args, **kwargs: [])

    def fake_turn(messages, tools, execute, settings):
        execute(tools[0]["function"]["name"], {
            "source": 1, "evidence": excerpt, "status": "changed", "when": str(new_day),
        })
        return "赛事公告已改期。", []

    monkeypatch.setattr("agent.opportunity_tools.chat_agent", fake_turn)
    path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(path)).run()
    app.checkbox(key=f"watch-{item['uid']}-0").check().run()
    assert not app.exception, app.exception
    pending, = saved_reminders()
    assert pending["when"] == str(old_day) and pending["review"]["when"] == str(new_day)
    app.button(key=f"apply-public-{item['uid']}").click().run()
    assert not app.exception, app.exception
    saved, = saved_reminders()
    assert saved["when"] == str(new_day) and saved["watch"] and "review" not in saved


def test_app_follows_undated_contest_until_official_deadline_is_confirmed(tmp_data_file, monkeypatch):
    today = datetime.now(CAMPUS_TZ).date()
    old_day, new_day = (today + timedelta(days=days) for days in (-7, 30))
    title = "2027 年全国大学生数学建模竞赛参赛队报名截止"
    url = "https://www.mcm.edu.cn/"
    uid = reminder(title, "赛事", None, url)["uid"]
    source = {"label": "组委会", "url": url, "text": f"上一届竞赛报名截止于{old_day}。"}
    monkeypatch.setenv("TAVILY_API_KEY", "test-only")
    monkeypatch.setattr("ui.opportunities.active_chat_settings", lambda: SimpleNamespace(api_key="test-only"))
    monkeypatch.setattr("agent.opportunity_tools.read_public_notice", lambda _: source)
    monkeypatch.setattr("agent.opportunity_tools.search_public", lambda *args, **kwargs: [])

    def fake_turn(messages, tools, execute, settings):
        name = tools[0]["function"]["name"]
        args = {"source": 1, "evidence": source["text"], "status": "changed"}
        assert '"现有日期": null' in messages[-1]["content"]
        if str(old_day) in source["text"]:
            assert "尚未到期" in execute(name, {**args, "when": str(old_day)})
            execute(name, {**args, "status": "unclear"})
        else:
            assert "等待" in execute(name, {**args, "when": str(new_day)})
        return "已核对公告。", []

    monkeypatch.setattr("agent.opportunity_tools.chat_agent", fake_turn)
    path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(path)).run()
    app.button(key=f"follow-{uid}").click().run()
    assert not app.exception, app.exception
    waiting, = saved_reminders()
    assert waiting["watch"] and waiting["when"] is None and not waiting.get("review")
    assert any(tab.label == "我的日历 · 0 · 1 待公布" for tab in app.tabs)
    assert not Calendar.from_ical(export_calendar([waiting])).walk("VEVENT")
    assert not check_opportunity_near()

    source["text"] = f"2027 年全国大学生数学建模竞赛参赛队的报名截止日为{new_day}。"
    app.button(key=f"review-source-{uid}").click().run()
    assert not app.exception, app.exception
    assert check_opportunity_near()[0].title == "关注事项公布日期"
    assert saved_reminders()[0]["when"] is None
    app.button(key=f"apply-public-{uid}").click().run()
    assert not app.exception, app.exception
    saved, = saved_reminders()
    assert saved["uid"] == uid and saved["when"] == str(new_day) and saved["watch"]
    assert any(tab.label == "我的日历 · 1" for tab in app.tabs)
    assert len(Calendar.from_ical(export_calendar([saved])).walk("VEVENT")) == 1
