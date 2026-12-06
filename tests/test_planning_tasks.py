"""Exercise each campus planning entry against its actual local stores."""
from contextlib import contextmanager
from datetime import datetime, timedelta
import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

from agent.planning_tasks import (
    BUDGET, COURSE, FITNESS, GROUP, OPPORTUNITY, confirm_planning_task, load_planning_task, record_group_replies,
    run_planning_task,
)
from agent.provider import ModelSettings
from modules import public_requirements
from modules.campus_planning import AVAILABLE, CAMPUSES, SLOT_FORMAT, read_invitation
from modules.finance import get_finance, save_transaction
from modules.fitness import get_health
from modules.fitness_plan import meal_targets, validate_training
from modules.opportunities import reminder, save_reminders
from modules.persistence import edit_user_data, import_courses, load_user_data
from modules.schedule import get_schedule
from modules.schedule_import import CAMPUS_TZ, WEEKDAYS


def call(name, **args):
    return name, args


@pytest.fixture
def model(monkeypatch):
    replies, requests = [], []

    def create(**kwargs):
        requests.append(kwargs)
        reply = replies.pop(0)
        calls = []
        if isinstance(reply, list):
            for index, (name, args) in enumerate(reply):
                calls.append(SimpleNamespace(id=f"{len(requests)}-{index}", function=SimpleNamespace(
                    name=name, arguments=json.dumps(args, ensure_ascii=False))))
        message = SimpleNamespace(tool_calls=calls, content=None if calls else reply)
        return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="tool_calls" if calls else "stop")])

    @contextmanager
    def connect(self):
        yield SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    monkeypatch.setattr(ModelSettings, "connect", connect)
    return replies, requests


def open_task(mode):
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30)
    app.session_state["chat_provider"] = ModelSettings.parse("http://localhost:11434/v1", "test", "")
    app.run()
    app.segmented_control(key="agent_workspace_mode").select(mode).run()
    assert not app.exception, app.exception
    return app


def chat(app, mode, text):
    app.chat_input(key=f"planning-prompt-{mode}").set_value(text).run()
    assert not app.exception, app.exception


def click(app, label):
    next(button for button in app.button if button.label == label).click().run()
    assert not app.exception, app.exception


def future_day(days=5):
    return datetime.now(CAMPUS_TZ).date() + timedelta(days=days)


def course(day, name, period, location="A101", *, recurring=False):
    row = {"weekday": WEEKDAYS[day.weekday()], "course": name, "time": period, "location": location, "type": "必修"}
    return row if recurring else {**row, "date": day.isoformat()}


def tool_results(requests):
    return [json.loads(msg["content"]) for req in requests for msg in req["messages"] if msg["role"] == "tool"]


def test_budget_turn_rejects_nested_parameters_before_accepting_a_correction(tmp_data_file, model):
    replies, requests = model
    day = str(future_day(0))
    replies.extend([[
        call("query_month_cash_plan", balance=500, bills=[{"date": day}], expected_income=[]),
        call("query_month_cash_plan", balance=500, bills=[{"date": day, "amount": True}], expected_income=[]),
        call("query_month_cash_plan", balance=500, bills=[{"date": day, "amount": 20, "other": 1}], expected_income=[]),
        call("query_month_cash_plan", balance=500, bills=[{"date": day, "amount": 20}], expected_income=[]),
    ], "已按 20 元的账单完成试算。"])
    settings = ModelSettings.parse("http://localhost:11434/v1", "fixture", "")

    state = run_planning_task(BUDGET, {}, "有 500 元，本月固定账单 20 元。", settings)

    results = [msg["content"] for msg in requests[-1]["messages"] if msg["role"] == "tool"]
    assert len(results) == 4
    assert "bills[0].amount" in results[0]
    assert "bills[0].amount" in results[1]
    assert "bills[0].other" in results[2]
    assert json.loads(results[-1])["fixed_cents"] == 2000
    assert state["result"]["fixed_cents"] == 2000


def test_mcp_catalog_projects_the_tools_used_by_general_chat_and_budget(tmp_data_file, model):
    from agent.schemas import tool_registry
    from modules.chat_engine import chat_agent
    from modules.persistence import get_extra_transactions
    from modules.tools import TOOL_SCHEMAS, execute_tool

    replies, requests = model
    replies.extend([[call("record_expense", item="课本", amount=24, category="学习用品")], "已记录。",
                    [call("query_month_cash_plan", balance=500, bills=[], expected_income=[])], "已试算。"])
    settings = ModelSettings.parse("http://localhost:11434/v1", "fixture", "")
    chat_agent([{"role": "user", "content": "记一笔 24 元的课本。"}], TOOL_SCHEMAS, execute_tool, settings)
    task = run_planning_task(BUDGET, {}, "有 500 元，没有待付账单。", settings)

    descriptors = tool_registry().mcp_tools()
    by_name = {row["name"]: row for row in descriptors}
    assert len(descriptors) == len(by_name)
    assert {"draft_opportunity_plan", "set_submission_rules", "record_calendar_review"} <= by_name.keys()
    for request, name in ((requests[0], "record_expense"), (requests[2], "query_month_cash_plan")):
        wire = next(tool["function"] for tool in request["tools"] if tool["function"]["name"] == name)
        assert by_name[name]["inputSchema"] == wire["parameters"]
    assert by_name["record_expense"]["title"] == "记录消费"
    assert by_name["record_expense"]["annotations"]["readOnlyHint"] is False
    assert by_name["delete_course"]["annotations"]["destructiveHint"] is True
    assert by_name["query_course_occurrences"]["annotations"]["readOnlyHint"] is True
    assert [row["item"] for row in get_extra_transactions()] == ["课本"]
    assert task["result"]["fixed_cents"] == 0


def test_opportunity_confirmation_keeps_other_blocks_and_reschedules_linked_deadline(tmp_data_file, model):
    replies, _ = model
    day = future_day(1)
    today = day - timedelta(days=1)
    import_courses([course(day, "物理实验", "08:00-09:00")], source="test")
    event = reminder("最终网报截止", "赛事", f"{day}T18:00+08:00", "https://example.edu.cn/notice")
    save_reminders([event])
    with edit_user_data() as data:
        data["planning_tasks"][GROUP] = {"saved": {"kind": "meeting", "data": {
            "title": "组会", "start": f"{day} 09:00", "minutes": 60,
        }}}
        training = validate_training([{"start": f"{day} 10:00", "minutes": 30, "sport": "运动"}],
                                     datetime.now(CAMPUS_TZ))
        data["fitness_plan"] = {"target": 1800, "meals": meal_targets(1800, [30, 40, 30]), "training": training}
    text = f"学院材料审核截止为 {day} 12:00。"
    replies.extend([[call("draft_opportunity_plan", title="竞赛报名", steps=[{
        "title": "学院审核", "due": f"{day} 12:00", "source": 0, "evidence": text,
    }], busy=[{"title": "其他安排", "start": f"{today} 00:00", "end": f"{day} 08:00"}])],
        "可以先准备材料，按时参加学院审核。"])
    app = open_task(OPPORTUNITY)
    app.number_input(key="opportunity-plan-minutes").set_value(60)
    app.selectbox(key="opportunity-plan-linked").set_value(event["uid"]).run()
    chat(app, OPPORTUNITY, text)
    draft = load_planning_task(OPPORTUNITY)
    assert draft["pending"]["data"]["start"] == f"{day} 10:40"
    assert load_user_data()["extra_todos"] == []
    click(app, "确认保存准备时段和待办")
    saved = load_planning_task(OPPORTUNITY)["saved"]
    assert len(load_user_data()["extra_todos"]) == 3
    assert confirm_planning_task(OPPORTUNITY, draft) == saved

    with edit_user_data() as data:
        data["opportunity_calendar"][event["uid"]]["when"] = f"{day}T11:50:00+08:00"
    app.run()
    click(app, "按新公告重新试算")
    updated = load_planning_task(OPPORTUNITY)["pending"]["data"]
    assert updated["start"] == saved["data"]["start"]
    click(app, "确认保存准备时段和待办")
    data = load_user_data()
    assert load_planning_task(OPPORTUNITY)["saved"]["receipt"] == saved["receipt"]
    assert len(data["extra_todos"]) == 3
    assert any(row.get("deadline_at") == f"{day} 11:50" for row in data["extra_todos"])

    with edit_user_data() as data:
        data["opportunity_calendar"][event["uid"]]["when"] = f"{day}T10:45:00+08:00"
    app.run()
    click(app, "按新公告重新试算")
    blocked = load_planning_task(OPPORTUNITY)
    assert not blocked["result"]["start"] and "pending" not in blocked
    assert len(load_user_data()["extra_todos"]) == 3
    click(app, "打开提交前检查")
    assert app.segmented_control(key="agent_workspace_mode").value == "提交前检查"


def test_group_waits_for_every_reply_and_confirms_export(tmp_data_file, model):
    day = future_day()
    import_courses([course(day, "实验", "14:00-15:00")], source="约时间测试")
    responses, requests = model
    responses.extend([[call("draft_invitation", title="实验组会", minutes=30, first=str(day), last=str(day),
                            from_hour=14, to_hour=19, invitees=2, travel_buffer=10)], "候选已准备。"])
    app = open_task(GROUP)
    chat(app, GROUP, "三个人，下午找时间开会。")
    assert "invitation" not in load_planning_task(GROUP)
    click(app, "确认生成邀约")
    task = load_planning_task(GROUP)
    poll = read_invitation(task["invitation"]["code"])
    assert all(start.hour >= 15 and start.strftime("%H:%M") != "15:00" for start in poll.starts)

    def submit_replies(page, text):
        next(widget for widget in page.text_area if widget.label == "组员回填码（每行一个）").set_value(text)
        click(page, "录入组员回填")

    votes = (AVAILABLE,) * len(poll.starts)
    first, second = (poll.reply(votes, name) for name in ("first", "second"))
    submit_replies(app, first + "\n" + first)
    # Starting a new app session keeps the outstanding invitation.
    app = open_task(GROUP)
    assert len(load_planning_task(GROUP)["invitation"]["replies"]) == 1
    responses.extend([[call("query_group_votes"), call("draft_meeting", slot=1)], "仍在等组员。"])
    chat(app, GROUP, "都空了吗？")
    assert "pending" not in load_planning_task(GROUP)
    assert any(result.get("remaining") == 1 for result in tool_results(requests))

    submit_replies(app, "invalid\n" + second)
    responses.extend([[call("draft_meeting", slot=1)], "已找到候选，请确认你本人也能到。"])
    chat(app, GROUP, "就第一个，我也能到。")
    click(app, "确认会面时间")
    saved = load_planning_task(GROUP)["saved"]
    assert saved["data"]["start"] == poll.starts[0].strftime(SLOT_FORMAT)
    assert app.get("download_button")


@pytest.mark.parametrize("first_mode, second_mode", [(GROUP, FITNESS), (FITNESS, GROUP)])
def test_meeting_and_training_cannot_confirm_overlapping_times(tmp_data_file, model, first_mode, second_mode):
    day = future_day()
    responses, requests = model
    settings = ModelSettings.parse("http://localhost:11434/v1", "test", "")
    profile = {"eligible": True, "target": 2100}

    def draft(mode, request):
        responses.extend([[request], "请确认。"])
        return run_planning_task(mode, load_planning_task(mode), "请准备计划。", settings, profile=profile)

    invitation = draft(GROUP, call("draft_invitation", title="实验组会", minutes=45, first=str(day), last=str(day),
                                   from_hour=16, to_hour=19, invitees=1, travel_buffer=0))
    confirm_planning_task(GROUP, invitation)
    group = load_planning_task(GROUP)
    poll = read_invitation(group["invitation"]["code"])
    record_group_replies(group, [poll.reply((AVAILABLE,) * len(poll.starts), "first")])
    meeting = call("draft_meeting", slot=1)
    training = call("draft_training_and_meals", sessions=[{"start": poll.starts[0].strftime(SLOT_FORMAT),
                                                            "minutes": 30, "sport": "跑步"}], shares=[30, 40, 30])
    calls = {GROUP: meeting, FITNESS: training}
    drafts = {mode: draft(mode, calls[mode]) for mode in calls}

    confirm_planning_task(first_mode, drafts[first_mode], fitness_target=2100)
    with pytest.raises(ValueError, match="重叠"):
        confirm_planning_task(second_mode, drafts[second_mode], fitness_target=2100)

    draft(second_mode, calls[second_mode])
    assert any("重叠" in result.get("detail", "") for result in tool_results(requests))
    if second_mode == GROUP:
        assert load_planning_task(GROUP)["saved"]["kind"] == "invitation"
        adjacent = call("draft_meeting", slot=2)
    else:
        assert not get_health()["fitness_plan"]
        later = (poll.starts[0] + timedelta(minutes=45)).strftime(SLOT_FORMAT)
        adjacent = call("draft_training_and_meals",
                        sessions=[{"start": later, "minutes": 30, "sport": "跑步"}], shares=[30, 40, 30])
    confirm_planning_task(second_mode, draft(second_mode, adjacent), fitness_target=2100)


def test_course_rejects_other_group_and_moves_one_occurrence(tmp_data_file, model, monkeypatch):
    day = future_day()
    new_day = day + timedelta(days=1)
    import_courses([course(day, "材料实验", "10:00-11:30", recurring=True),
                    course(new_day, "力学", "11:15-12:00")], source="调课测试")
    course_id = next(row["id"] for row in get_schedule(day) if row["course"] == "材料实验")
    evidence = f"B 组材料实验由 {day} 10:00 改到 {new_day} 11:00，教室 B203。"
    move = {"course_id": course_id, "old_date": str(day), "new_start": f"{new_day} 11:00", "minutes": 60,
            "location": "B203", "evidence": evidence, "notice_group": "B"}
    campus = next(iter(CAMPUSES))
    sent_queries = []

    def search_response(request, **kwargs):
        sent_queries.append(json.loads(request.data)["query"])
        return BytesIO(json.dumps({"results": [{"url": "https://school.example/public", "title": "公开通知",
                                                "raw_content": "公开实验补课公告"}]}).encode())

    monkeypatch.setenv("TAVILY_API_KEY", "test-search-key")
    monkeypatch.setattr(public_requirements, "urlopen", search_response)
    responses, requests = model
    responses.extend([[call("query_course_occurrences", date=str(day)),
                       call("draft_course_change", **move, student_group="A")], "A 组不受影响。"])
    app = open_task(COURSE)
    chat(app, COURSE, f"{evidence} 我是 A 组。")
    assert "pending" not in load_planning_task(COURSE)
    assert any(result.get("status") == "not_applicable" for result in tool_results(requests))
    app.text_input(key=f"public-topic-{COURSE}").set_value("公开实验补课通知").run()
    responses.extend([[call("query_public_search"), call("draft_course_change", **move, student_group="B"),
                       call("query_arrival", start=f"{new_day} 10:20", deadline=f"{new_day} 11:00",
                            campus=campus, activity=10)],
                      [call("query_public_source", source=1)], "这是预览，和力学冲突。"])
    chat(app, COURSE, "刚才说错了，我是 B 组。看看能否赶得上。")
    draft = load_planning_task(COURSE)
    assert draft["pending"]["data"]["move"]["overlap"]
    assert draft["result"]["walk"][1] > 0
    assert campus in draft["result"]["basis"]
    assert sent_queries == ["公开实验补课通知"]
    assert draft["public_sources"][0]["url"] == "https://school.example/public"
    assert any(row["id"] == course_id for row in get_schedule(day))
    click(app, "确认更新这一次课")
    saved = confirm_planning_task(COURSE, draft)
    rows = get_schedule(new_day)
    assert len([row for row in rows if row["location"] == "B203"]) == 1
    assert saved["receipt"] == next(row["id"] for row in rows if row["location"] == "B203")
    assert all(row["id"] != course_id for row in get_schedule(day))
    assert any(row["id"] == course_id for row in get_schedule(day + timedelta(days=7)))


def test_budget_preserves_expected_income_and_revalidates_ledger(tmp_data_file, model):
    today = datetime.now(CAMPUS_TZ).date()
    responses, _ = model
    inputs = {"balance": 500, "bills": [{"date": str(today), "amount": 100}],
              "expected_income": [{"date": str(today), "amount": 75}]}
    app = open_task(BUDGET)
    responses.extend([[call("query_month_ledger"), call("query_month_cash_plan", **inputs),
                       call("draft_month_budget")], "先采用保守方案。"])
    chat(app, BUDGET, "我现有500、今天账单100、还有75预计到账，请试算并准备预算。")
    first = load_planning_task(BUDGET)
    assert first["result"]["baseline"]["month_end_before_flexible_cents"] == 40_000
    assert first["result"]["with_income"]["month_end_before_flexible_cents"] == 47_500
    assert get_finance()["income"] == 0
    assert get_finance()["monthly_budget"] is None
    save_transaction("教材", 20, "学习用品")
    with pytest.raises(ValueError, match="更新"):
        confirm_planning_task(BUDGET, first)
    responses.extend([[call("query_month_cash_plan", **inputs), call("draft_month_budget")], "试算已更新。"])
    chat(app, BUDGET, "账本改了，按同样的账户余额再算一遍。")
    expected = load_planning_task(BUDGET)["pending"]["data"]["budget_cents"]
    click(app, "确认更新月预算")
    finance = get_finance()
    assert finance["monthly_budget"] == expected / 100
    assert finance["income"] == 0 and len(finance["recent_transactions"]) == 1


def test_fitness_uses_local_estimates_and_saves_separate_plan(tmp_data_file, model):
    day = future_day()
    import_courses([course(day, "材料实验", "10:00-11:30")], source="训练测试")
    responses, requests = model
    app = open_task(FITNESS)
    app.checkbox(key="plan-eligible").check().run()
    for key, value in {"plan-age": 22, "plan-height": 181.25, "plan-weight": 74.8, "plan-waist": 85.1,
                       "plan-target": 2100}.items():
        app.number_input(key=key).set_value(value)
    app.selectbox(key="plan-sex").select("男")
    app.selectbox(key="plan-activity").select("轻活动").run()
    click(app, "用维持估算填入目标")
    assert app.number_input(key="plan-target").value != 2100
    app.number_input(key="plan-target").set_value(2100).run()
    split = [25, 40, 35]
    responses.extend([[call("query_training_context", first=str(day)),
                       call("draft_training_and_meals", sessions=[{"start": f"{day} 10:10", "minutes": 30,
                                                                   "sport": "步行"}], shares=split)],
                      [call("draft_training_and_meals", sessions=[{"start": f"{day} 16:00", "minutes": 30,
                                                                   "sport": "步行"}], shares=split)], "这是训练草稿。"])
    chat(app, FITNESS, "给我排轻量训练和一日三餐，按我本地填写的总量。")
    draft = load_planning_task(FITNESS)["pending"]["data"]
    assert draft["training"][0]["start"] == f"{day} 16:00"
    assert [meal["kcal"] for meal in draft["meals"]] == [525, 840, 735]
    assert draft["estimates"]["体脂来源"].startswith("RFM")
    assert get_health()["fitness_plan"] == {}
    assert get_health()["workouts"] == []
    assert any("课表冲突" in result.get("detail", "") for result in tool_results(requests))
    prompt_data = json.dumps(requests, ensure_ascii=False)
    assert "181.25" not in prompt_data and "85.1" not in prompt_data
    app.number_input(key="plan-target").set_value(2200).run()
    assert next(button for button in app.button if button.label == "确认保存训练与三餐").proto.disabled
    app.number_input(key="plan-target").set_value(2100).run()
    click(app, "确认保存训练与三餐")
    assert get_health()["fitness_plan"] == draft
    click(app, "结束此任务")
    assert get_health()["fitness_plan"] == draft and not get_health()["workouts"]
    import_courses([course(day, "临时补课", "16:00-17:00")], source="训练测试更新")
    app.run()
    assert any("临时补课" in warning.value for warning in app.warning)
