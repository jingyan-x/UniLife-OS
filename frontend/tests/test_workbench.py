"""Run from the repository root with the backend browser extra and npm ci installed."""

import asyncio
import json
import os
import shutil
import socket
import subprocess
import threading
import time
import webbrowser
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path
from queue import Queue
from urllib.error import URLError
from urllib.request import urlopen
from uuid import uuid4
from zipfile import ZipFile

import pytest
import uvicorn
from docx import Document
from openpyxl import Workbook, load_workbook
from playwright.sync_api import expect, sync_playwright
from pydantic_ai import models
from pydantic_ai.messages import ModelResponse, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from pypdf import PdfReader

from backend.app.agents.harness import Models
from backend.app.main import create_app
from backend.tests.sample_files import certificate

ROOT = Path(__file__).resolve().parents[2]
MONDAY = date(2027, 3, 8)
NOTICE_WEEK = date.today() + timedelta(days=14 - date.today().weekday())
DUE = NOTICE_WEEK + timedelta(days=2)
DEADLINE = DUE.strftime("%Y-%m-%d 16:00")


def reply(messages, info):
    tool = info.output_tools[0]
    props = tool.parameters_json_schema["properties"]
    data = messages[-1].parts[-1].content
    if "ratings" in props:
        parsed = json.loads(data)
        examples = {"离散数学": ("high", "需要持续抽象推理。"), "大学英语": ("low", "以熟悉的表达练习为主。")}
        ratings = []
        for course in parsed["courses"]:
            load, reason = examples.get(course["title"], ("medium", "包含新知识的理解与应用。"))
            ratings.append({"ref": course["ref"], "load": load, "reason": reason})
        result = {"ratings": ratings}
    elif "items" in props:
        result = {
            "items": [
                dict(
                    kind="unavailable",
                    title="训练",
                    evidence="我周三晚上要训练",
                    weekdays=[3],
                    start_minute=1080,
                    end_minute=1260,
                )
            ]
            if "我周三晚上要训练" in data
            else []
        }
    elif "engine" in props:
        req = json.loads(data)
        if any(f.endswith((".docx", ".xlsx")) for f in req["files"]):
            engine = "form"
        elif req["files"]:
            engine = "asset"
        else:
            engine = "notice"
        result = {"engine": engine}
    elif "prerequisites" in props:
        result = dict(
            id=str(uuid4()),
            title="创新基金报名",
            is_relevant=True,
            relevance_reason="面向工学院",
            deadline=f"{DUE}T16:00:00+08:00",
            deadline_evidence=DEADLINE,
            prerequisites=[dict(action="请学院盖章", evidence="需学院盖章", suggested_lead_days=2)],
        )
    elif "fields" in props:
        result = dict(title="志愿证明", kind="proof", fields={"姓名": "Ada"})
    else:
        spec = json.loads(data)
        selected = spec["assets"][0]["id"] if spec["assets"] else None
        result = dict(
            mappings=[dict(slot=next(iter(spec["slots"])), asset_id=selected, field="姓名")]
            if selected
            else [],
            materials=[dict(requirement="志愿证明", asset_id=selected)],
            missing_fields=[],
            filename_pattern="{学院}-{材料名}",
        )
    return ModelResponse(parts=[ToolCallPart(tool.name, result)])


async def advise(messages, _info, *, markdown_gate):
    if any(t.name == "query_schedule" for t in _info.function_tools):
        part = messages[-1].parts[-1]
        if isinstance(part, ToolReturnPart):
            yield "已核对工具结果。"
        elif "英语改为中负荷" in json.loads(part.content)["message"]:
            yield {0: DeltaToolCall(name="execute_workbench_action", json_args=json.dumps({
                "action": "revise_course_loads", "arguments": {"changes": [
                    {"by": "course", "match": "英语", "load": "medium"},
                    {"by": "category", "match": "通识选修课", "load": "low"}]}}))}
        elif "下载这个月的账本" in json.loads(part.content)["message"]:
            yield {0: DeltaToolCall(name="open_local_control", json_args='{"control":"ledger_csv"}')}
        elif "打开模型设置" in json.loads(part.content)["message"]:
            yield {0: DeltaToolCall(name="open_local_control", json_args='{"control":"model_settings"}')}
        elif "评估本周课程负荷" in part.content:
            yield {0: DeltaToolCall(name="assess_course_load", json_args="{}")}
        elif "格式示例" in part.content:
            yield "### 本周安排\n\n- **查账本**\n- 查看课表\n\n"
            await asyncio.to_thread(markdown_gate.wait, 15)
            yield "| 日期 | 事项 |\n| --- | --- |\n| 周三 | 训练 |\n\n```text\n周末复盘\n```\n\n"
            yield "[学校网站](https://jw.suat-sz.edu.cn) · [本机文件](file:///test) <span id='raw-markup'>标记</span>"
        elif "入库" in part.content:
            yield {0: DeltaToolCall(name="save_assets", json_args="{}")}
        elif "刚才" in part.content and "我周三晚上要训练" in str(messages[:-1]):
            yield "刚才我们聊了周三训练。"
        else:
            yield "我在听。"
        return
    result = json.loads(messages[-1].parts[-1].content)
    yield f"本周自习变化 {result['delta']['weekly_free_study_hours']} 小时。"


@pytest.fixture
def markdown_gate():
    gate = threading.Event()
    yield gate
    gate.set()


@pytest.fixture
def workbench(tmp_path, monkeypatch, request, markdown_gate):
    monkeypatch.setattr(models, "ALLOW_MODEL_REQUESTS", False)
    def stream(messages, info):
        return advise(messages, info, markdown_gate=markdown_gate)

    model = FunctionModel(reply, stream_function=stream)
    with socket.socket() as front_socket:
        front_socket.bind(("127.0.0.1", 0))
        front_port = front_socket.getsockname()[1]
    origin = f"http://127.0.0.1:{front_port}"
    api = create_app(tmp_path / "data", Models(model, model), allowed_origins=(origin,))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        api_origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(api, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        vite_env = os.environ.copy()
        vite_env.pop("VITE_API_BASE_URL", None)
        vite_env["VITE_API_ORIGIN"] = api_origin
        if getattr(request, "param", "base_url") == "base_url":
            vite_env["VITE_API_BASE_URL"] = api_origin + "/"
            vite_env["VITE_API_ORIGIN"] = "http://127.0.0.1:1"
        vite = subprocess.Popen(
            [shutil.which("node"), "node_modules/vite/bin/vite.js", "--port", str(front_port)],
            cwd=ROOT / "frontend",
            env=vite_env,
        )
        try:
            for _ in range(100):
                assert vite.poll() is None, "Vite could not start on port 5173"
                try:
                    with urlopen(origin + "/@vite/client", timeout=0.5):
                        if server.started:
                            break
                except (OSError, URLError):
                    pass
                time.sleep(0.1)
            else:
                pytest.fail("Development servers did not become ready")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel=os.getenv("UNILIFE_BROWSER_CHANNEL") or None)
                page = browser.new_page(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(origin)
                expect(page.get_by_text("后端已连接", exact=True)).to_be_visible()
                page.get_by_role("button", name="个人资料", exact=True).click()
                dialog = page.get_by_role("dialog")
                for key, value in {"学院": "工学院", "专业": "计算机", "年级": "大一"}.items():
                    dialog.get_by_label(key, exact=True).fill(value)
                dialog.get_by_role("button", name="保存资料").click()
                expect(dialog).not_to_be_visible()
                yield page, api_origin
                assert not errors, errors
                browser.close()
        finally:
            vite.terminate()
            vite.wait(timeout=10)
            server.should_exit = True
            thread.join(timeout=10)


def feed(page, text, file=None):
    if file:
        page.get_by_label("选择文件", exact=True).set_input_files(file)
    page.get_by_role("textbox", name="投喂内容").fill(text)
    page.get_by_role("button", name="交给 Agent").click()


@pytest.mark.parametrize("workbench", ["legacy_origin", "base_url"], indirect=True)
def test_notice_approval_replay_then_schedule(workbench, tmp_path):
    page, api = workbench
    health = api + "/api/health"
    page.route(health, lambda route: route.abort("connectionrefused"))
    page.get_by_role("button", name="重新检测").click()
    expect(page.get_by_role("status")).to_contain_text("连接失败")
    page.unroute(health)
    with page.expect_response(lambda r: r.url == health and r.ok) as response:
        page.get_by_role("button", name="重新检测").click()
    assert response.value.header_value("access-control-allow-origin") == page.url.rstrip("/")
    source = f"工学院创新基金，需学院盖章，报名截止 {DEADLINE}。"
    schedule = f"{api}/api/schedule?start={NOTICE_WEEK}&end={NOTICE_WEEK + timedelta(days=7)}"
    feed(page, source)
    expect(page.get_by_text("建议提前办理 · 请学院盖章")).to_be_visible()
    assert not page.request.get(schedule).json()["tasks"]
    page.get_by_role("button", name="取消操作").click()
    expect(page.get_by_text("已取消", exact=True)).to_be_visible()
    assert not page.request.get(schedule).json()["tasks"]
    feed(page, source)
    expect(page.get_by_text("正式截止 · 创新基金报名")).to_be_visible()
    page.reload()
    expect(page.get_by_role("button", name="确认执行")).to_be_visible()
    page.screenshot(path=tmp_path / "notice-approval.png", full_page=True)
    page.set_viewport_size({"width": 375, "height": 812})
    expect(page.get_by_role("dialog", name="执行与审批")).to_be_visible()
    page.get_by_role("button", name="确认执行").click()
    expect(page.get_by_text("已完成", exact=True)).to_be_visible()
    page.get_by_role("button", name="关闭执行记录").click()
    page.get_by_role("button", name="查看截止周").click()
    expect(page.get_by_label("本周待办").get_by_text("请学院盖章", exact=True)).to_be_visible()
    tasks = page.request.get(schedule).json()["tasks"]
    early, final = sorted(tasks, key=lambda t: t["deadline"])
    assert early["deadline"].startswith(str(NOTICE_WEEK)) and final["depends_on"] == [early["id"]]
    page.get_by_role("button", name="一键无痛重排").click()
    page.get_by_role("button", name="执行记录", exact=True).click()
    expect(page.get_by_text("没有需要调整的时段。")).to_be_visible()


@pytest.mark.parametrize("suffix", [".docx", ".xlsx"])
def test_form_missing_proof_then_download_real_bundle(workbench, tmp_path, suffix):
    page, _ = workbench
    path = tmp_path / ("申请表" + suffix)
    if suffix == ".docx":
        doc = Document()
        doc.add_paragraph("申请人：{{姓名}}")
        doc.save(path)
    else:
        book = Workbook()
        book.active["A1"] = "申请人姓名"
        book.save(path)
    feed(page, "填好模板并附上志愿证明。", path)
    expect(page.get_by_label("缺失材料").get_by_text("志愿证明", exact=True)).to_be_visible()
    pdf = certificate()
    transfer = page.evaluate_handle(
        """bytes => {
        const data = new DataTransfer();
        data.items.add(new File([Uint8Array.from(bytes)], 'proof.pdf', {type: 'application/pdf'}));
        return data;
    }""",
        list(pdf),
    )
    page.get_by_label("投喂内容").dispatch_event("drop", {"dataTransfer": transfer})
    feed(page, "将证明存入资产库。")
    page.get_by_role("button", name="确认执行").click()
    expect(page.get_by_label("数字资产").get_by_text("志愿证明", exact=True)).to_be_visible()
    feed(page, "请用资产库填写申请表并打包。", path)
    expect(page.get_by_text("A…", exact=True)).to_be_visible()
    page.screenshot(path=tmp_path / "form-approval.png", full_page=True)
    expect(page.get_by_role("link", name="下载申报材料")).to_have_count(0)
    page.get_by_role("button", name="确认执行").click()
    with page.expect_download() as download:
        page.get_by_role("link", name="下载申报材料").first.click()
    with ZipFile(download.value.path()) as archive:
        assert archive.read("附件/工学院-志愿证明.pdf") == pdf
        assert "Ada" in PdfReader(BytesIO(archive.read("合并材料.pdf"))).pages[0].extract_text()
        filled = BytesIO(archive.read("填写结果" + suffix))
        if suffix == ".docx":
            assert Document(filled).paragraphs[0].text == "申请人：Ada"
        else:
            assert load_workbook(filled).active["A2"].value == "Ada"


def test_live_simulation_and_streamed_advice_leave_schedule_intact(workbench, tmp_path):
    page, api = workbench
    end = MONDAY + timedelta(days=7)
    schedule = f"{api}/api/schedule?start={MONDAY}&end={end}"
    page.get_by_role("button", name="录入课程或考试").click()
    editor = page.get_by_role("dialog", name="课程与考试")
    editor.get_by_label("名称").fill("线性代数")
    editor.get_by_label("开始时间").fill(f"{MONDAY}T09:00")
    editor.get_by_label("结束时间").fill(f"{MONDAY}T11:00")
    editor.get_by_label("学分（选填）").fill("2")
    editor.get_by_role("button", name="保存时段").click()
    expect(page.get_by_role("button", name="线性代数")).to_be_visible()
    before = page.request.get(schedule).json()
    page.get_by_role("button", name="负载推演", exact=True).click()
    page.get_by_label("推演周").fill(MONDAY.isoformat())
    slider = page.get_by_role("slider", name="每周课外投入")
    slider.focus()
    slider.press("Home")
    slider.press("ArrowRight")
    # 98 hours less a two-hour class and two credits of self-study, then 2.5 new hours.
    expect(page.get_by_label("每周自习余量")).to_contain_text("91.5")
    page.get_by_role("button", name="听取取舍建议").click()
    expect(page.get_by_text("本周自习变化 -2.5 小时。").first).to_be_visible()
    page.screenshot(path=tmp_path / "workload.png", full_page=True)
    assert page.request.get(schedule).json() == before
    page.set_viewport_size({"width": 375, "height": 812})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="执行记录").click()
    expect(page.get_by_label("Agent 执行记录")).to_be_visible()
    page.screenshot(path=tmp_path / "mobile-drawer.png")


def test_course_assessment_explains_old_backend_and_exposes_pre_stream_failures(workbench):
    page, api = workbench
    monday = page.locator(".week-nav b").inner_text()[:10]
    block = dict(id=str(uuid4()), course_id=str(uuid4()), school="suat", kind="class",
                 title="离散数学", cognitive_load="medium", start=monday+"T09:00:00+08:00",
                 end=monday+"T09:40:00+08:00")
    schedule = {"blocks": [block], "tasks": [], "conflicts": []}
    page.route(api + "/api/schedule?*", lambda route: route.fulfill(json=schedule))
    pending = []
    page.route(api + "/api/agent/stream", lambda route: pending.append(route))
    page.reload()
    action = page.get_by_role("button", name="评估课程负荷", exact=True)
    expect(action).to_be_disabled()
    expect(page.get_by_text("当前后端版本不支持课程负荷评估。", exact=False)).to_be_visible()
    assert not pending

    schedule["course_load_reasons"] = {}
    page.get_by_role("button", name="重新读取课表").click()
    expect(action).to_be_enabled()
    page.get_by_role("button", name="收起助手").click()
    with page.expect_request(api + "/api/agent/stream"):
        action.click()
    trace = page.get_by_label("Agent 执行记录", exact=True)
    expect(trace).to_be_visible()
    expect(page.get_by_text("正在评估本周课程…", exact=True)).to_be_visible()
    page.get_by_role("button", name="收起助手").click()
    page.get_by_role("button", name="查看评估进度").click()
    expect(trace).to_be_visible()
    assert len(pending) == 1
    pending[0].fulfill(status=422, json={"error": {"code": "invalid_request", "message": "课程评估请求被拒绝"}})
    expect(trace.get_by_role("alert")).to_have_text("课程评估请求被拒绝")
    expect(page.get_by_role("button", name="重试课程评估")).to_be_enabled()


def test_week_calendar_places_actual_periods_and_merges_only_matching_classes(workbench, tmp_path):
    page, api = workbench
    start = date.fromisoformat(page.locator(".week-nav b").inner_text()[:10])
    sessions = [
        ("离散数学", "周一", "08:30-09:10", "A201", "M1"),
        ("离散数学", "周一", "09:15-09:55", "A201", "M1"),
        ("离散数学", "周一", "10:00-10:40", "B102", "M1"),
        ("离散数学", "周一", "10:45-11:25", "B102", "M2"),
        ("离散数学", "周一", "13:30-14:10", "B102", "M2"),
        ("大学英语", "周二", "08:30-09:10", "C302", "E1"),
        ("研讨课", "周二", "08:45-09:15", "B102", "S1"),
        ("晚间实验", "周三", "18:30-19:55", "A201", "L1"),
    ]
    csv = "课程名称,星期,上课时间,地点,课程代码,周次\n" + "\n".join(",".join(row) + ",1" for row in sessions)
    response = page.request.post(api + "/api/schools/suat/timetable/file", data={
        "csv": csv, "term": {"start": str(start), "weeks": 1},
    })
    assert response.ok
    endpoint = f"{api}/api/schedule?start={start}&end={start + timedelta(days=7)}"
    for _ in range(50):
        if len(page.request.get(endpoint).json()["blocks"]) == 8:
            break
        time.sleep(0.1)
    original = page.request.get(endpoint).json()["blocks"]
    assert len(original) == 8
    page.reload()
    week = page.get_by_label("一周日程", exact=True)
    math = week.get_by_role("button", name="离散数学")
    expect(math).to_have_count(4)
    def box(button):
        return button.evaluate("""el => {
            const r = el.getBoundingClientRect(), day = el.parentElement.getBoundingClientRect();
            return {x: r.left - day.left, y: r.top - day.top, width: r.width, height: r.height};
        }""")

    first, afternoon = box(math.first), box(math.last)
    english = box(week.get_by_role("button", name="大学英语"))
    seminar = box(week.get_by_role("button", name="研讨课"))
    evening = box(week.get_by_role("button", name="晚间实验"))
    assert abs(first["y"] - english["y"]) < 1
    assert first["height"] / english["height"] == pytest.approx(85 / 40, abs=0.04)
    px_per_minute = (evening["y"] - first["y"]) / 600
    assert afternoon["y"] - first["y"] == pytest.approx(300 * px_per_minute, abs=1)
    assert english["x"] + english["width"] <= seminar["x"] + 1
    math.first.click()
    details = page.get_by_role("dialog", name="离散数学")
    expect(details).to_contain_text("08:30–09:10")
    expect(details).to_contain_text("09:15–09:55")
    expect(details).to_contain_text("课间 5 分钟")
    details.get_by_role("button", name="关闭").click()
    week.screenshot(path=tmp_path / "week-desktop.png")
    assert page.request.get(endpoint).json()["blocks"] == original
    page.get_by_role("button", name="评估课程负荷").click()
    preview = page.get_by_label("操作审批")
    expect(preview).to_contain_text("这 5 门课")
    expect(preview).to_contain_text("需要持续抽象推理")
    preview.get_by_role("button", name="取消操作").click()
    expect(page.get_by_text("已取消", exact=True)).to_be_visible()
    assert page.request.get(endpoint).json()["blocks"] == original
    page.get_by_role("button", name="打开对话").click()
    chat = page.get_by_label("连续对话", exact=True)
    chat.get_by_label("聊天消息").fill("评估本周课程负荷")
    chat.get_by_role("button", name="发送").click()
    preview.get_by_role("button", name="确认执行").click()
    expect(page.get_by_role("button", name="评估课程负荷")).to_have_count(0)
    expect(page.get_by_text("本周 5 门教务课已评估，点开课程可查看依据。")).to_be_visible()
    assessed = page.request.get(endpoint).json()
    assert len(assessed["course_load_reasons"]) == 5
    assert {b["cognitive_load"] for b in assessed["blocks"]} == {"low", "medium", "high"}
    math.first.click()
    expect(details).to_contain_text("负荷依据 · 需要持续抽象推理。")
    details.get_by_role("button", name="关闭").click()
    week.screenshot(path=tmp_path / "week-assessed.png")
    page.set_viewport_size({"width": 390, "height": 844})
    page.get_by_role("button", name="关闭执行记录").click()
    week.get_by_role("button", name="晚间实验").click()
    expect(page.get_by_role("dialog", name="晚间实验")).to_be_visible()
    page.keyboard.press("Escape")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    week.screenshot(path=tmp_path / "week-mobile.png")

    friday = start + timedelta(days=4)
    overnight = dict(id=str(uuid4()), kind="class", title="夜间观测",
                     start=f"{friday}T23:30:00+08:00", end=f"{friday + timedelta(days=1)}T01:00:00+08:00")
    assert page.request.put(api + "/api/schedule/blocks/" + overnight["id"], data=overnight).ok
    page.reload()
    pieces = week.get_by_role("button", name="夜间观测")
    expect(pieces).to_have_count(2)
    expect(pieces.first).to_contain_text("23:30–24:00")
    expect(pieces.last).to_contain_text("00:00–01:00")
    pieces.last.click()
    expect(page.get_by_role("dialog", name="课程与考试").get_by_label("名称")).to_have_value("夜间观测")


def test_chat_executes_course_corrections_and_local_actions_from_other_views(workbench):
    page, api = workbench
    monday = page.locator(".week-nav b").inner_text()[:10]
    end = date.fromisoformat(monday) + timedelta(days=14)
    csv = ("课程名称,星期,上课时间,课程性质,周次\n大学英语拓展,周一,09:00-10:00,必修,1-2\n"
           "微短剧创作,周二,09:00-10:00,通识选修,1-2")
    assert page.request.post(api + "/api/schools/suat/timetable/file",
                             data={"csv": csv, "term": {"start": monday, "weeks": 2}}).ok
    endpoint = f"{api}/api/schedule?start={monday}&end={end}"
    for _ in range(50):
        if len(page.request.get(endpoint).json()["blocks"]) == 4:
            break
        time.sleep(0.1)
    page.reload()
    page.get_by_role("button", name="数字资产", exact=True).click()
    chat = page.get_by_label("连续对话", exact=True)

    def send(text):
        chat.get_by_label("聊天消息").fill(text)
        chat.get_by_role("button", name="发送").click()

    send("英语改为中负荷，所有通识选修课都是低负荷")
    preview = chat.get_by_label("操作审批")
    expect(preview).to_contain_text("大学英语拓展")
    expect(preview).to_contain_text("微短剧创作")
    assert page.request.get(endpoint).json()["course_load_reasons"] == {}
    preview.get_by_role("button", name="确认执行").click()
    receipt = chat.get_by_label("课表写入回执")
    expect(receipt).to_contain_text("已写入课表 · 2 门课")
    assert {b["title"]: b["cognitive_load"] for b in page.request.get(endpoint).json()["blocks"]} == {
        "微短剧创作": "low", "大学英语拓展": "medium"}
    page.reload()
    expect(receipt).to_contain_text("大学英语拓展")
    page.get_by_label("一周日程").get_by_role("button", name="大学英语拓展").click()
    expect(page.get_by_role("dialog", name="大学英语拓展")).to_contain_text("你在对话中将这门课设为中负荷")
    page.keyboard.press("Escape")
    send("下载这个月的账本")
    link = chat.get_by_role("link", name="下载月度账本")
    expect(link).to_be_visible()
    assert page.request.get(link.get_attribute("href")).headers["content-type"].startswith("text/csv")
    send("打开模型设置")
    chat.get_by_role("button", name="打开模型设置").click()
    expect(chat.get_by_label("模型 API Key")).to_be_visible()


def test_chat_remembers_recurring_time_and_restores_conversations(workbench, tmp_path):
    page, api = workbench
    chat = page.get_by_label("连续对话", exact=True)
    chat.get_by_label("聊天消息").fill("我周三晚上要训练")
    chat.get_by_role("button", name="发送").click()
    card = chat.get_by_label("偏好记忆卡")
    expect(card).to_contain_text("18:00–21:00")
    week = page.get_by_label("一周日程")
    expect(week.get_by_text("训练", exact=True)).to_have_count(0)
    card.get_by_role("button", name="记住", exact=True).click()
    expect(week.get_by_text("训练", exact=True)).to_be_visible()
    stored = page.request.get(api + "/api/chat/memories").json()
    assert len(stored) == 1 and stored[0]["weekdays"] == [3]
    page.reload()
    expect(chat.get_by_label("偏好记忆卡")).to_contain_text("已记住")
    expect(week.get_by_text("训练", exact=True)).to_be_visible()
    chat.get_by_label("聊天消息").fill("刚才我们聊了什么？")
    chat.get_by_role("button", name="发送").click()
    expect(chat.get_by_text("刚才我们聊了周三训练。", exact=True)).to_be_visible()
    page.screenshot(path=tmp_path / "chat-memory.png", full_page=True)
    chat.get_by_role("button", name="新建会话").click()
    expect(chat.get_by_text("这是新的一段对话。")).to_be_visible()
    chat.get_by_label("历史会话").select_option(stored[0]["session_id"])
    chat.get_by_role("button", name="撤销记忆").click()
    expect(week.get_by_text("训练", exact=True)).to_have_count(0)
    page.get_by_role("button", name="收起助手").click()
    expect(chat).to_have_count(0)
    page.get_by_role("button", name="打开对话").click()
    expect(chat.get_by_text("已撤销 · 训练")).to_be_visible()


def test_chat_attachment_approval_refreshes_asset_view(workbench):
    page, api = workbench
    chat = page.get_by_label("连续对话", exact=True)
    chat.get_by_label("聊天附件").set_input_files(
        {"name": "志愿证明.txt", "mimeType": "text/plain", "buffer": b"Ada"}
    )
    chat.get_by_label("聊天消息").fill("请把这个证明入库")
    chat.get_by_role("button", name="发送").click()
    button = chat.get_by_role("button", name="确认执行")
    expect(button).to_be_visible()
    assert not page.request.get(api + "/api/assets").json()["items"]
    button.click()
    expect(page.get_by_label("数字资产", exact=True).get_by_text("志愿证明", exact=True)).to_be_visible()
    expect(chat.get_by_text("已核对工具结果。", exact=True)).to_be_visible()


def test_assistant_markdown_stream_and_history(workbench, markdown_gate, tmp_path):
    page, _ = workbench
    chat = page.get_by_label("连续对话", exact=True)
    chat.get_by_label("聊天消息").fill("给我一个格式示例")
    chat.get_by_role("button", name="发送").click()
    try:
        expect(chat.get_by_role("heading", name="本周安排")).to_be_visible()
        expect(chat.locator("li strong")).to_have_text("查账本")
        expect(chat.get_by_role("cell", name="训练")).to_have_count(0)
    finally:
        markdown_gate.set()
    expect(chat.get_by_role("cell", name="训练")).to_be_visible()
    expect(chat.get_by_role("button", name="新建会话")).to_be_enabled()
    page.reload()
    expect(chat.locator("li strong")).to_have_text("查账本")
    expect(chat.locator("pre code")).to_have_text("周末复盘\n")
    expect(chat.get_by_role("link", name="学校网站")).to_have_attribute("href", "https://jw.suat-sz.edu.cn")
    expect(chat.get_by_role("link", name="本机文件")).to_have_count(0)
    expect(chat.locator("#raw-markup")).to_have_count(0)
    chat.locator(".reply").screenshot(path=tmp_path / "reply.png")


def test_model_settings_confirmed_edit_failure_and_reset(workbench, tmp_path):
    page, origin = workbench
    settings = page.get_by_role("button", name="模型设置", exact=True)
    settings.click()
    active = page.get_by_label("当前模型配置")
    expect(active).to_contain_text("启动配置")
    page.get_by_label("模型 API Key").fill("local-test-only")
    page.get_by_label("对话模型 ID").fill("desk-model")
    page.get_by_role("button", name="应用模型").click()
    expect(active).to_contain_text("desk-model")
    expect(page.get_by_text("模型已应用。下一条消息将使用 desk-model。")).to_be_visible()
    expect(page.get_by_label("模型 API Key")).to_have_count(0)
    assert page.request.get(origin + "/api/model-settings").json()["strong"] == "desk-model"
    page.locator(".model-settings").screenshot(path=tmp_path / "applied.png")
    page.reload()
    settings.click()
    expect(active).to_contain_text("desk-model")
    page.get_by_role("button", name="更换模型").click()
    expect(page.get_by_label("模型 API Key")).to_have_value("")
    expect(page.get_by_label("对话模型 ID")).to_have_value("desk-model")
    page.get_by_label("模型 API Key").fill("local-test-only")
    page.get_by_label("对话模型 ID").fill("another-model")
    endpoint = origin + "/api/model-settings"
    page.route(endpoint, lambda route: route.fulfill(status=503, json={"error": {"message": "暂时无法保存"}}))
    page.get_by_role("button", name="应用模型").click()
    expect(page.get_by_role("alert")).to_have_text("暂时无法保存")
    expect(active).to_contain_text("desk-model")
    page.unroute(endpoint)
    page.get_by_role("button", name="取消更换").click()
    page.get_by_role("button", name="恢复启动配置").click()
    expect(active).to_contain_text("启动配置")
    expect(page.get_by_label("模型 API Key")).to_be_visible()
    assert page.request.get(endpoint).json() == {}


def test_native_daily_and_campus_tools_use_one_workbench(workbench, tmp_path):
    page, _ = workbench
    uri = page.url
    page.get_by_role("button", name="生活记录", exact=True).click()
    ledger = page.get_by_label("收支项目")
    ledger.fill("书店")
    page.get_by_label("金额（元）", exact=True).fill("24")
    page.get_by_role("button", name="保存流水").click()
    expect(page.get_by_text("支出 ¥24", exact=False).first).to_be_visible()
    cover = page.locator(".life-cover")
    expect(cover.locator("img")).to_have_js_property("naturalWidth", 176)
    page.get_by_text("设置预算", exact=True).click()
    page.get_by_label("预算（元）", exact=True).fill("100")
    page.get_by_role("button", name="保存月预算").click()
    expect(cover).to_contain_text("预算已用 24%")
    assert "24%" in cover.locator(".life-ring").evaluate("(el) => getComputedStyle(el).backgroundImage")
    cover.screenshot(path=tmp_path / "life-ledger.png")
    page.get_by_role("button", name="健康与训练").click()
    page.get_by_role("button", name="喝水 +1 杯").click()
    expect(page.get_by_text("饮水 1 杯", exact=False)).to_be_visible()
    page.screenshot(path=tmp_path / "native-life.png", full_page=True)
    cover.screenshot(path=tmp_path / "life-training.png")
    page.get_by_role("button", name="待办与旅行", exact=True).click()
    expect(cover).to_contain_text("待完成")
    page.set_viewport_size({"width": 390, "height": 844})
    cover.screenshot(path=tmp_path / "life-plans.png")
    page.get_by_role("button", name="机会日历", exact=True).click()
    expect(cover).to_contain_text("已关注")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    cover.screenshot(path=tmp_path / "life-calendar.png")
    page.set_viewport_size({"width": 1440, "height": 1000})
    page.get_by_role("button", name="校园工具", exact=True).click()
    page.get_by_role("button", name="我现在赶得上吗").click()
    page.get_by_label("出发时间（北京）").fill("2027-03-08T12:00")
    page.get_by_label("最晚到达（留空取下一门课）").fill("2027-03-08T13:00")
    page.get_by_role("button", name="估算最晚出发时间").click()
    expect(page.get_by_role("heading", name="按估算赶得上")).to_be_visible()
    page.get_by_role("button", name="模型设置", exact=True).click()
    menu = page.get_by_label("模型平台")
    for name in (
        "智谱 GLM",
        "MiniMax（国内）",
        "阶跃星辰",
        "Anthropic / Claude",
        "腾讯混元（TokenHub）",
        "小米 MiMo",
    ):
        menu.select_option(label=name)
    expect(page.get_by_label("连续对话", exact=True)).to_be_visible()
    assert page.url == uri and len(page.context.pages) == 1


def test_suat_default_browser_extension_syncs_repeats_and_moves_classes(
    workbench, tmp_path, monkeypatch
):
    """Only the OS browser launcher and the school's authenticated page are substituted."""
    page, api = workbench
    opened = Queue()
    link = page.get_by_role("link", name="下载 UniLife 扩展 ZIP", exact=True)
    expect(link).to_have_css("color", "rgb(36, 91, 131)")
    await_next = page.get_by_role("button", name="已解压，下一步")
    await_next.click()
    expect(page.get_by_text("第 2 步 / 共 3 步", exact=False)).to_be_visible()
    page.get_by_role("button", name="已加载，去验证").click()
    expect(page.get_by_role("button", name="刷新本页并验证")).to_be_visible()

    def open_default(url, *, new):
        assert new == 2
        opened.put(url)
        return True

    monkeypatch.setattr(webbrowser, "open", open_default)
    extension = tmp_path / "extension"
    bundle = page.request.get(api + "/api/schools/suat/extension.zip")
    assert bundle.ok
    with ZipFile(BytesIO(bundle.body())) as zip_file:
        for name in (
            "manifest.json",
            "timetable.js",
            "sync-worker.js",
            "connect.js",
            "export.js",
            "portal.js",
        ):
            extension.mkdir(exist_ok=True)
            (extension / name).write_bytes(zip_file.read(name))
    context = page.context.browser.browser_type.launch_persistent_context(
        tmp_path / "school-profile",
        headless=True,
        channel=os.getenv("UNILIFE_BROWSER_CHANNEL") or "chromium",
        args=[f"--disable-extensions-except={extension}", f"--load-extension={extension}"],
    )
    school_url = "https://jw.suat-sz.edu.cn/student/for-std/course-table"
    school_page = context.new_page()
    probe = context.new_page()
    probe.goto(page.url)
    expect(probe.get_by_role("button", name="扩展已就绪 · v1.4.1")).to_be_visible()
    probe.close()
    clock = "第1节"
    day = "周一"
    grid = False

    def school(route):
        if route.request.url.endswith("/student/for-std/exam-arrange"):
            route.fulfill(
                content_type="text/html; charset=utf-8",
                body="""<table><tr><th>时间地点</th><th>课程名称</th><th>状态</th></tr>
              <tr><td>2027-05-13 13:30~15:00 模拟校区 A楼 A101 座位号(8)</td><td>示例课 期末</td><td>未结束</td></tr></table>""",
            )
            return
        if route.request.url.endswith("/student/for-std/grade/sheet"):
            route.fulfill(
                content_type="text/html; charset=utf-8",
                body="""<h3>2026-2027-1</h3><table><tr><td>课程名称</td><td>学分</td><td>绩点</td><td>成绩</td></tr>
              <tr><td>样例课</td><td>2</td><td>3.5</td><td>85</td></tr></table>""",
            )
            return
        if route.request.url.endswith("/fixture-login"):
            route.fulfill(
                content_type="text/html; charset=utf-8",
                body='<a href="/fixture-signed">完成模拟登录</a>',
            )
            return
        if route.request.url.endswith("/fixture-signed"):
            route.fulfill(
                content_type="text/html",
                headers={"Set-Cookie": "school_fixture=signed-in; Path=/; Secure; SameSite=Lax"},
                body="<script>location.replace('/student/for-std/course-table')</script>",
            )
            return
        if not route.request.url.startswith(
            school_url
        ) or "school_fixture=signed-in" not in route.request.all_headers().get("cookie", ""):
            route.fulfill(
                content_type="text/html", body="<script>location.replace('/fixture-login')</script>"
            )
            return
        body = (
            "<meta charset=utf-8><table><tr><th>课程名称</th><th>星期</th><th>时间</th>"
            "<th>周次</th><th>地点</th><th>学分</th></tr><tr>"
            f"<td>深理工数学</td><td>{day}</td><td>{clock}</td><td>1-2</td><td>A201</td><td>2</td></tr></table>"
        )
        if grid:
            headers = "".join(f"<th>周{d}</th>" for d in "一二三四五")
            tile = (
                "<div class=tdHtml><div class=course-name>线性代数</div><div>DEMO101-01</div>"
                "<div>(1~2(单),2~2(双)周)&nbsp;(3节)&nbsp;模拟 A202&nbsp;&nbsp;示例教师</div></div>"
            )
            body = (
                "<meta charset=utf-8><table><thead><tr><th>节次</th>" + headers + "</tr></thead><tbody>"
                "<tr><th>第3节 11:00 ~ 11:45</th><td>"
                + tile
                + tile
                + "</td><td></td><td></td><td></td><td></td></tr></tbody></table>"
            )
        route.fulfill(
            content_type="text/html; charset=utf-8",
            body=f"<p>学期起始日期: {MONDAY}</p><p>全部周次</p>" + body,
        )

    context.route("https://jw.suat-sz.edu.cn/**", school)

    def handoff(first=False):
        school_page.goto(opened.get(timeout=8), wait_until="commit")
        if first:
            school_page.get_by_role("link", name="完成模拟登录").click(timeout=12000)

    try:
        manual = dict(
            id=str(uuid4()),
            title="个人研讨",
            kind="class",
            start=f"{MONDAY}T13:00:00+08:00",
            end=f"{MONDAY}T14:00:00+08:00",
        )
        assert page.request.put(api + "/api/schedule/blocks/" + manual["id"], data=manual).ok
        endpoint = api + f"/api/schedule?start={MONDAY}&end={MONDAY + timedelta(weeks=2)}"
        ui = page.get_by_label("深圳理工课表同步")
        sync = ui.get_by_role("button", name="导入教务信息")
        ui.get_by_label("考试安排", exact=True).check()
        ui.get_by_label("各学期成绩", exact=True).check()
        sync.click()
        handoff(first=True)
        ui.get_by_label("第1节开始").fill("09:00")
        ui.get_by_label("第1节结束").fill("10:00")
        ui.get_by_role("button", name="应用节次时间").click()
        expect(ui).to_contain_text("新增 2、修改 0、移除 0")
        expect(ui).to_contain_text("读到考试 1 场、成绩 1 条")
        academic = page.request.get(api + "/api/schools/suat/records").json()
        assert [(e["location"], e["seat"]) for e in academic["exams"]] == [("模拟校区 A楼 A101", "8")]
        assert academic["grades"][0]["grade"] == "85"
        expect(page.get_by_label("一周日程").get_by_text("深理工数学", exact=True)).to_be_visible()
        first = page.request.get(endpoint).json()["blocks"]
        sync.click()
        handoff()
        expect(ui).to_contain_text("新增 0、修改 0、移除 0", timeout=20000)
        expect(ui).to_contain_text("本次新增或更新 0 场考试、0 条成绩")
        assert page.request.get(endpoint).json()["blocks"] == first
        day, clock = "周二", "10:00-12:00"
        sync.click()
        handoff()
        confirm = ui.get_by_role("button", name="确认更新此学期")
        expect(confirm).to_be_visible(timeout=20000)
        assert page.request.get(endpoint).json()["blocks"] == first
        # Another local client saves its manual record after this preview was generated.
        assert page.request.put(api + "/api/schedule/blocks/" + manual["id"], data=manual).ok
        confirm.click()
        expect(ui).to_contain_text("预览后日程有变化")
        assert page.request.get(endpoint).json()["blocks"] == first
        confirm.click()
        expect(ui).to_contain_text("新增 2、修改 0、移除 2")
        blocks = page.request.get(endpoint).json()["blocks"]
        assert [b for b in first if b["id"] == manual["id"]] == [
            b for b in blocks if b["id"] == manual["id"]
        ]
        assert [b["start"] for b in blocks if b["school"] == "suat"] == [
            "2027-03-09T10:00:00+08:00",
            "2027-03-16T10:00:00+08:00",
        ]
        page.screenshot(path=tmp_path / "suat-sync.png", full_page=True)
        page.get_by_role("button", name="负载推演", exact=True).click()
        page.get_by_label("推演周").fill(str(MONDAY))
        expect(page.get_by_label("每周自习余量")).to_contain_text("93")
        page.get_by_role("button", name="情报与日程", exact=True).click()
        grid = True
        sync.click()
        handoff()
        expect(confirm).to_be_visible(timeout=20000)
        ui.get_by_role("button", name="取消同步").click()
        expect(ui).to_contain_text("已取消本次同步")
        assert page.request.get(endpoint).json()["blocks"] == blocks
        sync.click()
        handoff()
        confirm.click()
        expect(page.get_by_label("一周日程").get_by_text("线性代数", exact=True)).to_be_visible()
        grid_blocks = page.request.get(endpoint).json()["blocks"]
        assert {(b["location"], b["teacher"]) for b in grid_blocks if b["school"] == "suat"} == {
            ("模拟 A202", "示例教师")
        }
        assert [(b["start"][11:16], b["end"][11:16]) for b in grid_blocks if b["school"] == "suat"] == [
            ("11:00", "11:45")
        ] * 2
    finally:
        context.close()


def test_file_import_uses_the_same_parser_for_nested_week_ranges(workbench):
    page, api = workbench
    school = page.get_by_label("深圳理工课表同步", exact=True)
    school.get_by_text("不用扩展，导入文件或粘贴表格", exact=True).click()
    content = school.get_by_role("textbox", name="表格内容", exact=True)
    source = """<p>学期起始日期: 2027-03-08</p><table><thead><tr><th>时间</th><th>星期一</th><th>星期二</th><th>星期三</th><th>星期四</th><th>星期五</th></tr></thead><tbody>
    <tr><th>第1节<br>8:30 ~ 9:10</th><td><div class="tdHtml"><div class="course-name">演示课</div><div>DEMO-01</div>
    <div>(2~4(双),8~16(双)周)&nbsp;(1节)&nbsp;A区 101&nbsp;&nbsp;演示教师</div></div></td></tr>
    </tbody></table><script>throw Error('School HTML should never run')</script>"""
    content.fill(source)
    go = school.get_by_role("button", name="导入这份表格")
    go.click()
    expect(school).to_contain_text("共 7 个时段，新增 7")
    stored = page.request.get(api + "/api/schedule?start=2027-03-08&end=2027-07-01").json()["blocks"]
    assert sorted((date.fromisoformat(b["start"][:10]) - MONDAY).days // 7 + 1 for b in stored) == [
        2,
        4,
        8,
        10,
        12,
        14,
        16,
    ]
    assert {(b["start"][11:16], b["end"][11:16], b["location"], b["teacher"]) for b in stored} == {
        ("08:30", "09:10", "A区 101", "演示教师")
    }
    go.click()
    expect(school).to_contain_text("新增 0、修改 0、移除 0")
    school.get_by_label("导入表格类型").select_option("grades")
    content.fill(
        "<h3>2026-2027-1</h3><table><tr><td>课程名称</td><td>学分</td><td>绩点</td><td>成绩</td></tr><tr><td>样例</td><td>3</td><td>3.0</td><td>合格</td></tr></table>"
    )
    go.click()
    expect(school).to_contain_text("读到考试 0 场、成绩 1 条")
