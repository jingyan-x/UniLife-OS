import json
from datetime import date, timedelta
from uuid import UUID, uuid4

import pytest
from pydantic_ai.messages import ModelResponse, RetryPromptPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from app.agents.harness import Models, RequestError
from app.main import create_app
from app.models.contracts import AgentRequest, ApprovalDecision
from app.tools.calendar import schedule_view
from app.tools.student_life import overview
from app.tools.suat_edu.adapter import SUATAdapter, Term
from app.tools.suat_edu.sync import reconcile
from sample_files import certificate


WEEK = date(2027, 3, 8)


def setup_chat(tmp_path, calls):
    returns = []
    steps = iter(calls)

    def extract(_, info):
        tool = info.output_tools[0]
        data = {"items": []} if "items" in tool.parameters_json_schema["properties"] else {
            "rules": [{"group": "主文件", "kind": "文件数量", "value": "1", "evidence": "提交一份 PDF"}]
        }
        return ModelResponse(parts=[ToolCallPart(tool.name, data)])

    async def respond(messages, info):
        part = messages[-1].parts[-1]
        assert not isinstance(part, RetryPromptPart), str(part.content)
        if isinstance(part, ToolReturnPart):
            returns.append(part.content)
        step = next(steps, None)
        if callable(step):
            step = step(returns)
        if step:
            name, arguments = step
            assert name in {t.name for t in info.function_tools}
            yield {0: DeltaToolCall(name=name, json_args=json.dumps(arguments, ensure_ascii=False))}
        else:
            yield "已核对执行结果。"

    app = create_app(tmp_path, Models(FunctionModel(extract), FunctionModel(stream_function=respond)))
    h = app.state.harness
    sid = UUID(h.store.chat.create()["id"])
    return h, sid, returns


def action(name, **kwargs):
    return "execute_workbench_action", {"action": name, "arguments": kwargs}


async def turn(h, sid, text, decide="confirm", before=None, files=()):
    run = h.start(
        AgentRequest(
            request_id=uuid4(),
            session_id=sid,
            text=text,
            workspace_view="agenda",
            view_week=WEEK,
            file_ids=list(files),
        )
    )
    previews = []
    async for frame in run.stream(0):
        event = json.loads(frame.split(b"data: ")[1])
        if event["type"] == "hitl_required":
            card = event["payload"]
            previews.append(card)
            if before:
                before()
            decision = ApprovalDecision(
                run_id=run.id,
                revision=card["revision"],
                decision="cancel" if decide == "cancel" else "confirm",
            )
            if decide == "stale":
                h.store.save([("sample", "stale", {"changed": True})])
                with pytest.raises(RequestError):
                    h.decide(UUID(card["task_id"]), decision)
            else:
                h.decide(UUID(card["task_id"]), decision)
    return event, previews


@pytest.mark.anyio
@pytest.mark.parametrize("decision", ["confirm", "cancel", "stale"])
async def test_existing_course_and_official_category_edits(tmp_path, decision):
    edits = [
        dict(by="course", match="英语", load="medium"),
        dict(by="category", match="通识选修课", load="low"),
    ]
    h, sid, _ = setup_chat(
        tmp_path,
        [
            ("describe_workbench_action", {"action": "revise_course_loads"}),
            action("revise_course_loads", changes=edits),
        ],
    )
    csv = (
        "课程名称,星期,上课时间,周次,课程性质\n大学英语拓展,周一,09:00-10:00,1-2,必修\n"
        "微短剧创作,周一,12:00-13:00,2,通识选修\n未知性质,周二,11:00-12:00,1-2,\n"
    )
    adapter, term = SUATAdapter(), Term(start=WEEK, weeks=2)
    blocks = adapter.blocks(csv.encode(), term)
    reconcile(h.store, "suat", term, blocks, apply=True)
    unique = {str(b.course_id): b.title for b in blocks.values()}
    h.store.save(
        [
            (
                "course_load",
                k,
                {
                    "course_id": k,
                    "load": "low" if v.startswith("大学英语") else "high",
                    "reason": "初次评估",
                },
            )
            for k, v in unique.items()
        ]
    )
    previous = h.store.snapshot("course_load")[1]["course_load"]

    def unchanged():
        assert h.store.snapshot("course_load")[1]["course_load"] == previous

    event, cards = await turn(h, sid, "英语改为中负荷，所有通识选修课都是低负荷", decision, unchanged)
    assert len(cards) == 1 and len(cards[0]["diff"]) == 2
    assert "缺少类别" in cards[0]["summary"]
    if decision != "confirm":
        unchanged()
        assert (
            event["type"] == "error"
            if decision == "stale"
            else event["payload"]["status"] == "cancelled"
        )
        return
    receipt = event["payload"]["result"]
    assert receipt["kind"] == "course_load_update" and len(receipt["changes"]) == 2
    assert reconcile(h.store, "suat", term, blocks, apply=True).updated == 0
    reopened = create_app(tmp_path).state.harness.store
    assert reopened.chat.history(sid)["turns"][-1]["result"] == receipt
    view = schedule_view(reopened, WEEK, WEEK + timedelta(weeks=2))
    assert {b.title: b.cognitive_load for b in view.blocks} == {
        "大学英语拓展": "medium",
        "微短剧创作": "low",
        "未知性质": "high",
    }


@pytest.mark.anyio
async def test_ambiguous_names_and_unknown_categories_do_not_write(tmp_path):
    edits = [
        dict(by="course", match="英语", load="medium"),
        dict(by="category", match="通识选修", load="low"),
    ]
    h, sid, results = setup_chat(tmp_path, [action("revise_course_loads", changes=edits)])
    term = Term(start=WEEK, weeks=1)
    csv = "课程名称,星期,上课时间,周次\n大学英语,周一,09:00-10:00,1\n英语口语,周二,09:00-10:00,1\n"
    reconcile(h.store, "suat", term, SUATAdapter().blocks(csv.encode(), term), apply=True)
    event, cards = await turn(h, sid, "英语改为中，通识选修改为低")
    assert event["payload"]["status"] == "completed" and not cards
    assert "匹配多门课" in results[-1] and "没有标注" in results[-1]
    assert h.store.snapshot("course_load")[1]["course_load"] == []


@pytest.mark.anyio
async def test_several_actions_one_chat_retains_every_receipt(tmp_path):
    h, sid, _ = setup_chat(
        tmp_path,
        [
            action(
                "update_profile", major="数学", grade="大一", college="理学院", daily_energy_budget=300
            ),
            action(
                "save_fixed_period",
                title="答辩",
                kind="exam",
                start="2027-03-08T10:00:00+08:00",
                end="2027-03-08T11:00:00+08:00",
            ),
            (
                "record_life",
                {"change": {"kind": "money", "title": "午餐", "amount": 12, "category": "餐饮"}},
            ),
            action("cash_plan", balance=600),
            ("open_local_control", {"control": "ledger_csv"}),
        ],
    )
    event, cards = await turn(h, sid, "改专业，排答辩，记午餐，试算余额并导出账本")
    assert event["payload"]["status"] == "completed" and len(cards) == 3
    assert (
        h.store.get("profile", "me")["major"] == "数学" and overview(h.store)["finance"]["spent"] == 12
    )
    assert schedule_view(h.store, WEEK, WEEK + timedelta(days=7)).blocks[0].title == "答辩"
    bundle = h.store.chat.history(sid)["turns"][-1]["result"]
    assert [r["kind"] for r in bundle["items"]] == ["write_receipt"] * 3 + ["local_control"]
    assert bundle["items"][-1]["control"] == "ledger_csv"


@pytest.mark.anyio
async def test_chat_file_operations_use_selected_uploads_and_keep_local_report(tmp_path):
    h, sid, results = setup_chat(
        tmp_path,
        [
            action("extract_requirements", index=1),
            action("check_submission", main=[1]),
            action("import_ledger", index=2),
            ("open_local_control", {"control": "opportunity_ics"}),
        ],
    )
    files = []
    for filename, body in [
        ("requirements.pdf", certificate()),
        ("流水.csv", f"日期,类型,项目,分类,金额\n{date.today()},支出,食堂午餐,餐饮,12.50".encode()),
    ]:
        key = uuid4()
        files.append(key)
        (h.store.directory("uploads") / str(key)).write_bytes(body)
        h.store.save([("upload", key, {"id": str(key), "filename": filename})])
    event, cards = await turn(
        h, sid, "读取第一个附件并检查，导入第二个附件的账本，导出机会日历", files=files
    )
    assert event["payload"]["status"] == "completed" and len(cards) == 1
    assert "Volunteer" in results[0]
    assert "Ada" not in results[1]
    assert overview(h.store, date.today())["finance"]["spent"] == 12.5
    items = event["payload"]["result"]["items"]
    assert [r["kind"] for r in items] == ["submission_report", "write_receipt", "local_control"]
    assert items[0]["checks"] and items[-1]["control"] == "opportunity_ics"


@pytest.mark.anyio
async def test_campus_tools_work_from_agenda_and_local_controls_are_typed(tmp_path):
    day = date.today() + timedelta(days=1)
    h, sid, results = setup_chat(
        tmp_path,
        [
            action("campus_options"),
            (
                "check_arrival",
                {
                    "trip": {
                        "campus": "深理工 · 光明主校区",
                        "span": "同一片区",
                        "speed": 75,
                        "activity": 5,
                        "buffer": 2,
                        "start": f"{day}T12:00",
                        "deadline": f"{day}T13:00",
                    }
                },
            ),
            action("query_notices", relevant=False),
            ("open_local_control", {"control": "academic_records"}),
            ("open_local_control", {"control": "model_settings"}),
        ],
    )
    event, cards = await turn(h, sid, "算赶路时间，查已过滤通知，打开成绩与模型设置")
    assert not cards and event["payload"]["status"] == "completed"
    assert "赶得上" in results[1]
    assert [r["control"] for r in event["payload"]["result"]["items"]] == [
        "academic_records",
        "model_settings",
    ]


@pytest.mark.anyio
async def test_chat_sync_requires_consent_before_school_handoff(tmp_path, monkeypatch):
    from types import SimpleNamespace

    h, sid, _ = setup_chat(tmp_path, [action("sync_school", resources=["exams", "grades"])])
    requests = []

    def start(term, resources):
        requests.append(resources)
        return SimpleNamespace(state="waiting")

    monkeypatch.setattr(h.school_sync, "start", start)

    def before():
        assert requests == []

    event, cards = await turn(h, sid, "同步我的考试和成绩", before=before)
    assert len(cards) == 1 and requests == [["exams", "grades"]]
    assert event["payload"]["result"]["control"] == "school_sync"


@pytest.mark.anyio
async def test_personal_controls_and_rules_chain_uses_current_tool_results(tmp_path):
    from app.models.chat import Candidate
    # Prefer actual IDs returned by the previous tool, as the real model must.
    h, sid, results = setup_chat(tmp_path, [
        action("list_memories"),
        lambda replies: action("update_memory", id=json.loads(replies[-1])[0]["id"], decision="remember"),
        action("query_profile"), action("model_status"),
        action("draft_submission_rules", text="提交一份 PDF。"),
    ])
    h.store.chat.suggest(sid, uuid4(), Candidate(kind="preference", title="英语中负荷", evidence="英语中负荷"))
    event, cards = await turn(h, sid, "记住候选偏好，查看模型和资料，然后起草材料规则")
    assert event["payload"]["status"] == "completed" and len(cards) == 1
    assert h.store.snapshot("memory")[1]["memory"][0]["title"] == "英语中负荷"
    assert set(json.loads(results[3])) == {"fast", "strong"}


@pytest.mark.anyio
async def test_meeting_fitness_and_capacity_from_the_same_chat(tmp_path):
    day = date.today() + timedelta(days=2)
    h, sid, results = setup_chat(tmp_path, [
        ("prepare_invitation", {"meeting": {"title": "组会", "minutes": 30,
                                            "starts": [f"{day} 14:00", f"{day} 16:00"]}}),
        lambda replies: action("meeting_replies", invitation=json.loads(replies[-1])["invitation"],
                               participant="student", votes=["可来", "不能来"]),
        ("estimate_fitness", {"profile": {"age": 21, "height": 175, "weight": 70, "sex": "男", "activity": "轻活动"}}),
        action("fit_commitment", title="实验报告", due=f"{day}T22:00:00+08:00", minutes=30),
    ])
    h.store.save([("profile", "me", dict(id=str(uuid4()), college="工学院", major="物理", grade="大一",
                                         daily_energy_budget=400, goals=[]))])
    event, cards = await turn(h, sid, "准备组会，计算体测参考并检查能否接下实验报告")
    assert not cards and event["payload"]["status"] == "completed"
    assert json.loads(results[1])["reply"] and json.loads(results[2])
    assert json.loads(results[3])["blocks"]


@pytest.mark.anyio
async def test_recheck_public_notice_with_approval_and_local_source_fixture(tmp_path, monkeypatch):
    from app import campus_api
    from app.tools.student_life import Reminder, SaveLife, apply_change
    calls = []
    def source(url):
        calls.append(url)
        return {"text": "新的申报时间"}
    monkeypatch.setattr(campus_api.public_requirements, "read_public_notice", source)
    h, sid, results = setup_chat(tmp_path, [
        ("query_life", {"section": "reminders"}),
        lambda responses: action("recheck_notice", uid=json.loads(responses[-1])[0]["uid"]),
    ])
    url = "https://example.edu/notice"
    apply_change(h.store, SaveLife(id=uuid4(), change=Reminder(kind="reminder", title="学术会议",
                                                              category="学术会议", source=url)))
    def before():
        assert calls == []
    event, cards = await turn(h, sid, "复查我的会议提醒", before=before)
    assert event["payload"]["status"] == "completed" and len(cards) == 1 and calls == [url]
    assert overview(h.store)["reminders"][0]["checked_hash"]
