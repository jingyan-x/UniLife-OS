"""Run from the repository root with the backend browser extra and npm ci installed."""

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
ORIGIN = "http://127.0.0.1:5173"
MONDAY = date(2027, 3, 8)
NOTICE_WEEK = date.today() + timedelta(days=14 - date.today().weekday())
DUE = NOTICE_WEEK + timedelta(days=2)
DEADLINE = DUE.strftime("%Y-%m-%d 16:00")


def reply(messages, info):
    tool = info.output_tools[0]
    props = tool.parameters_json_schema["properties"]
    data = messages[-1].parts[-1].content
    if "items" in props:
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


async def advise(messages, _info):
    if any(t.name == "query_schedule" for t in _info.function_tools):
        part = messages[-1].parts[-1]
        if isinstance(part, ToolReturnPart):
            yield "已核对工具结果。"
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
def workbench(tmp_path, monkeypatch):
    monkeypatch.setattr(models, "ALLOW_MODEL_REQUESTS", False)
    model = FunctionModel(reply, stream_function=advise)
    api = create_app(tmp_path / "data", Models(model, model))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        api_origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(api, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        vite = subprocess.Popen(
            [shutil.which("node"), "node_modules/vite/bin/vite.js"],
            cwd=ROOT / "frontend",
            env={**os.environ, "VITE_API_ORIGIN": api_origin},
        )
        try:
            for _ in range(100):
                assert vite.poll() is None, "Vite could not start on port 5173"
                try:
                    with urlopen(ORIGIN + "/@vite/client", timeout=0.5):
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
                page.goto(ORIGIN)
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


def test_notice_approval_replay_then_schedule(workbench, tmp_path):
    page, api = workbench
    health = api + "/api/health"
    page.route(health, lambda route: route.abort("connectionrefused"))
    page.get_by_role("button", name="重新检测").click()
    expect(page.get_by_role("status")).to_contain_text("连接失败")
    page.unroute(health)
    with page.expect_response(lambda r: r.url == health and r.ok) as response:
        page.get_by_role("button", name="重新检测").click()
    assert response.value.header_value("access-control-allow-origin") == ORIGIN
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


def test_suat_default_browser_extension_syncs_repeats_and_moves_classes(
    workbench, tmp_path, monkeypatch
):
    """Only the OS browser launcher and the school's authenticated page are substituted."""
    page, api = workbench
    opened = Queue()

    def open_default(url, *, new):
        assert new == 2
        opened.put(url)
        return True

    monkeypatch.setattr(webbrowser, "open", open_default)
    extension = tmp_path / "extension"
    bundle = page.request.get(api + "/api/schools/suat/extension.zip")
    assert bundle.ok
    with ZipFile(BytesIO(bundle.body())) as zip_file:
        for name in ("manifest.json", "timetable.js", "sync-worker.js", "connect.js", "export.js"):
            extension.mkdir(exist_ok=True)
            (extension / name).write_bytes(zip_file.read(name))
    context = page.context.browser.browser_type.launch_persistent_context(
        tmp_path / "school-profile",
        headless=True,
        channel=os.getenv("UNILIFE_BROWSER_CHANNEL") or "chromium",
        args=[f"--disable-extensions-except={extension}", f"--load-extension={extension}"],
    )
    school_url = "https://jw.suat-sz.edu.cn/student/for-std/course-table"
    context.add_cookies([{"name": "school_fixture", "value": "signed-in", "url": school_url}])
    school_page = context.new_page()
    clock = "第1节"
    day = "周一"
    grid = False

    def school(route):
        if not route.request.url.startswith(
            school_url
        ) or "school_fixture=signed-in" not in route.request.all_headers().get("cookie", ""):
            route.fulfill(status=401, body="Sign in on the school site")
            return
        body = (
            "<meta charset=utf-8><table><tr><th>课程名称</th><th>星期</th><th>时间</th>"
            "<th>周次</th><th>地点</th><th>学分</th></tr><tr>"
            f"<td>深理工数学</td><td>{day}</td><td>{clock}</td><td>1-2</td><td>A201</td><td>2</td></tr></table>"
        )
        if grid:
            headers = "".join(f"<th>周{d}</th>" for d in "一二三四五")
            body = (
                "<meta charset=utf-8><table><thead><tr><th>节次</th>" + headers + "</tr></thead><tbody>"
                "<tr><th>第3节 11:00-11:45</th><td><span class=course-name>线性代数</span>"
                "(1-2周)(3节)地点：A202</td><td></td><td></td><td></td><td></td></tr></tbody></table>"
            )
        route.fulfill(content_type="text/html; charset=utf-8", body=body)

    context.route("https://jw.suat-sz.edu.cn/**", school)

    def handoff():
        school_page.goto(opened.get(timeout=8), wait_until="commit")
        school_page.get_by_role("button", name="同步到 UniLife", exact=True).click(timeout=12000)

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
        sync = ui.get_by_role("button", name="同步深理工教务")
        sync.click()
        dialog = page.get_by_role("dialog", name="深理工学期设置")
        dialog.get_by_label("教学第一周的周一").fill(str(MONDAY))
        dialog.get_by_label("学期周数").fill("2")
        dialog.get_by_role("button", name="打开默认浏览器同步").click()
        handoff()
        ui.get_by_label("第1节开始").fill("09:00")
        ui.get_by_label("第1节结束").fill("10:00")
        ui.get_by_role("button", name="应用节次时间").click()
        expect(ui).to_contain_text("新增 2、修改 0、移除 0")
        expect(page.get_by_label("一周日程").get_by_text("深理工数学", exact=True)).to_be_visible()
        first = page.request.get(endpoint).json()["blocks"]
        sync.click()
        handoff()
        expect(ui).to_contain_text("新增 0、修改 0、移除 0")
        assert page.request.get(endpoint).json()["blocks"] == first
        day, clock = "周二", "10:00-12:00"
        sync.click()
        handoff()
        confirm = ui.get_by_role("button", name="确认更新此学期")
        expect(confirm).to_be_visible()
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
        expect(confirm).to_be_visible()
        ui.get_by_role("button", name="取消同步").click()
        expect(ui).to_contain_text("已取消本次同步")
        assert page.request.get(endpoint).json()["blocks"] == blocks
        sync.click()
        handoff()
        confirm.click()
        expect(page.get_by_label("一周日程").get_by_text("线性代数", exact=True)).to_be_visible()
        grid_blocks = page.request.get(endpoint).json()["blocks"]
        assert [(b["start"][11:16], b["end"][11:16]) for b in grid_blocks if b["school"] == "suat"] == [
            ("11:00", "11:45")
        ] * 2
    finally:
        context.close()
