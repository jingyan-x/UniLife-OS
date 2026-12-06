from io import BytesIO
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread
from zipfile import ZipFile

import pytest
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from streamlit.testing.v1 import AppTest

from agent import task_runtime
from agent.provider import ModelSettings
from agent.submission_task import confirm_submission_todo, load_submission_task
from agent.submission_rules import extract_rule_draft
from modules.persistence import get_extra_todos
from modules.submission_check import (
    ANONYMITY, BODY_PAGES, COUNT, FAIL, FORMAT, MAIN, MANUAL, MEMBERS, NAME, PASS, PDF_PAGES, REVIEW, SIZE, SUPPORT,
    SubmissionFile, check_submission, parse_rules,
)
from modules.submission_documents import IdentityTerms, extract_requirements
from modules import public_requirements
from modules import submission_documents
from ui import submission_check, submission_task


def _zip(*names: str) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name in names:
            archive.writestr(name, "fixture")
    return buffer.getvalue()


def _pdf(pages: int = 1, text: str = "Submission fixture", author: str = "") -> bytes:
    writer = PdfWriter()
    for _ in range(pages):
        page = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 72 700 Td ({text}) Tj ET".encode("ascii"))
        page.replace_contents(stream)
    if author:
        writer.add_metadata({"/Author": author})
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_checks_assignment_files_and_exposes_manual_requirements():
    rows = [
        {"group": MAIN, "kind": COUNT, "value": "1"},
        {"group": MAIN, "kind": FORMAT, "value": ".pdf"},
        {"group": MAIN, "kind": NAME, "value": "A1_报告.pdf", "evidence": "文件命名为 A1_报告.pdf。"},
        {"group": MAIN, "kind": SIZE, "value": "0.000004"},
        {"group": MAIN, "kind": MANUAL, "value": "人工核对正文匿名要求。"},
        {"group": SUPPORT, "kind": MEMBERS, "value": "README.md, data/input.csv"},
    ]
    files = {
        MAIN: [SubmissionFile("final.pdf", _pdf())],
        SUPPORT: [SubmissionFile("support.zip", _zip("project/README.md", "other/input.csv"))],
    }
    results = check_submission(parse_rules(rows), files)
    assert {result.rule: result.status for result in results} == {
        COUNT: PASS, FORMAT: PASS, NAME: FAIL, SIZE: FAIL, MANUAL: REVIEW, MEMBERS: FAIL, "PDF 页数": PASS,
    }
    assert results[2].evidence == rows[2]["evidence"]
    assert "data/input.csv" in next(item.detail for item in results if item.rule == MEMBERS)


@pytest.mark.parametrize("archive_bytes", [b"not a zip", _zip("../README.md")])
def test_corrupt_or_unsafe_archive_fails_with_only_extension_rule(archive_bytes):
    rules = parse_rules([{"group": SUPPORT, "kind": FORMAT, "value": ".zip"}])
    results = check_submission(rules, {SUPPORT: [SubmissionFile("materials.zip", archive_bytes)]})
    assert results[0].status == PASS  # The extension itself matches.
    assert results[-1].status == FAIL


def test_dashboard_can_check_without_model_configuration(tmp_data_file):
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
    assert not app.exception, app.exception
    next(widget for widget in app.file_uploader if widget.label == MAIN).set_value([
        ("提交报告.pdf", _pdf(), "application/pdf"),
    ]).run()
    next(widget for widget in app.selectbox if widget.label == "检查模板").select("报告 PDF + 支撑材料 ZIP").run()
    next(widget for widget in app.file_uploader if widget.label == SUPPORT).set_value([
        ("提交附件.zip", _zip("README.md"), "application/zip"),
    ])
    next(widget for widget in app.button if widget.label == "开始检查").click().run()
    assert not app.exception, app.exception
    report = next(frame.value for frame in app.dataframe if "检查项" in frame.value.columns)
    assert set(report["结果"]) == {PASS}
    assert "ZIP 目录" in report["检查项"].values
    assert "提交附件.zip" not in tmp_data_file.read_text(encoding="utf-8")


def test_rule_extraction_fills_editable_draft_and_rejects_unquoted_evidence(tmp_data_file):
    requirements = "请交一份 PDF。匿名要求见课程附件。"
    replies = iter([
        {"rules": [{"group": MAIN, "kind": FORMAT, "value": ".pdf", "evidence": "请交一份 PDF。"},
                   {"group": MAIN, "kind": MANUAL, "value": "核对匿名要求", "evidence": "匿名要求见课程附件。"}]},
        {"rules": [{"group": MAIN, "kind": SIZE, "value": "3", "evidence": "文件不得超过 3 MB。"}]},
    ])
    received = []

    class Provider(BaseHTTPRequestHandler):
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append(request)
            body = json.dumps({
                "id": "submission-draft", "object": "chat.completion", "created": 1, "model": request["model"],
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": json.dumps(next(replies))}}],
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Provider) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            settings = ModelSettings.parse(f"http://127.0.0.1:{server.server_port}/v1", "fixture", "")
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
            app.session_state["chat_provider"] = settings
            app.run()
            next(widget for widget in app.text_area if widget.label == "提交要求文字（可粘贴或修订）").set_value(requirements).run()
            next(widget for widget in app.button if widget.label == "AI 提取规则").click().run()
            assert not app.exception, app.exception
            assert next(widget for widget in app.selectbox if widget.label == "检查模板").value == "自定义规则"
            rules = next(frame.value for frame in app.dataframe if "evidence" in frame.value.columns)
            assert rules["kind"].tolist() == [FORMAT, MANUAL]
            with pytest.raises(ValueError, match="依据"):
                extract_rule_draft(requirements, settings)
        finally:
            server.shutdown()
            thread.join()

    assert all(request["messages"][-1] == {"role": "user", "content": requirements} for request in received)
    assert all("tools" not in request for request in received)


def test_agent_preflight_resumes_rechecks_and_commits_only_after_confirmation(tmp_data_file, monkeypatch):
    requirement = "Submit at most 2 pages. Include README.md in your support archive."
    deadline = "2099-12-31"
    calls, searches = [], []

    def search_response(request, **kwargs):
        searches.append(json.loads(request.data)["query"])
        return BytesIO(json.dumps({"results": [{
            "url": "https://contest.example/other-batch", "title": "另一届竞赛",
            "raw_content": "Submit at most 8 pages.",
        }]}).encode())

    monkeypatch.setenv("TAVILY_API_KEY", "test-search-key")
    monkeypatch.setattr(public_requirements, "urlopen", search_response)

    def tool(name, **args):
        return name, args

    def reply(request):
        step = len(calls) - 1
        context_line = request["messages"][0]["content"].rsplit("\n", 1)[-1]
        context = json.loads(context_line[context_line.index("{"):])
        source = context["sources"][0]["source_id"]
        rules = [
            {"group": MAIN, "kind": PDF_PAGES, "value": "2", "evidence": "Submit at most 2 pages."},
            {"group": SUPPORT, "kind": MEMBERS, "value": "README.md",
             "evidence": "Include README.md in your support archive."},
        ]
        if step == 0:
            return [tool("query_requirement_source", source_id=source),
                    tool("set_submission_rules", source_id=source, rules=[{**rules[0], "kind": "未知规则"}]),
                    tool("set_submission_rules", source_id=source, rules=[{**rules[0], "evidence": "Fake quote."}])]
        if step == 1:
            return [tool("set_submission_rules", source_id=source, rules=rules), tool("query_submission_check")]
        if step == 2:
            return "请补传你要交的文件。"
        if step == 3:
            return [tool("query_public_requirements"), tool("query_submission_check"),
                    tool("add_todo", task="未经确认的待办", deadline=deadline)]
        if step == 4:
            return [tool("draft_revision_todo", deadline=deadline)]
        if step == 5:
            return "材料已查，待办草稿可以审阅。"
        if step == 6:
            return [tool("query_submission_check"), tool("draft_revision_todo", deadline=deadline)]
        return "已用替换后的文件复查。"

    class Provider(BaseHTTPRequestHandler):
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append(request)
            outcome = reply(request)
            message = {"role": "assistant"}
            if isinstance(outcome, list):
                message["tool_calls"] = [
                    {"id": f"{len(calls)}-{i}", "type": "function",
                     "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}
                    for i, (name, args) in enumerate(outcome)
                ]
            else:
                message["content"] = outcome
            body = json.dumps({
                "id": "preflight-task", "object": "chat.completion", "created": 1, "model": request["model"],
                "choices": [{"index": 0, "message": message,
                             "finish_reason": "tool_calls" if isinstance(outcome, list) else "stop"}],
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    def open_task(server):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30)
        app.session_state["chat_provider"] = ModelSettings.parse(
            f"http://127.0.0.1:{server.server_port}/v1", "fixture", "",
        )
        app.run()
        app.segmented_control(key="agent_workspace_mode").select("提交前检查").run()
        assert not app.exception, app.exception
        return app

    with ThreadingHTTPServer(("127.0.0.1", 0), Provider) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            app = open_task(server)
            app.file_uploader(key="preflight-0-requirement").set_value(
                ("instructions.pdf", _pdf(text=requirement), "application/pdf"),
            ).run()
            app.chat_input(key="preflight-0-prompt").set_value("先读老师的要求，随后我补传文件。").run()
            assert len(load_submission_task()["rules"]) == 2
            assert not load_submission_task().get("report")

            app = open_task(server)
            assert any("请补传" in text.value for text in app.text)
            app.file_uploader(key=f"preflight-0-{MAIN}").set_value([
                ("final-secret.pdf", _pdf(4), "application/pdf"),
            ]).run()
            app.file_uploader(key=f"preflight-0-{SUPPORT}").set_value([
                ("support-secret.zip", _zip("data.csv"), "application/zip"),
            ]).run()
            app.text_input(key="preflight-0-public").set_value("公开课程 ABC 本届").run()
            app.chat_input(key="preflight-0-prompt").set_value("核对材料，联网看看，准备修改待办。").run()
            first_report = load_submission_task()
            assert any(row["status"] == FAIL for row in first_report["report"][MAIN]["rows"])
            assert any(source["url"] == "https://contest.example/other-batch"
                       for source in first_report["sources"].values() if source["kind"] == "public")
            assert first_report["todo"]["deadline"] == deadline
            assert get_extra_todos() == []

            app.text_area(key="preflight-0-pasted").set_value("另一份要求：只能交一页。").run()
            assert next(button for button in app.button if button.label == "确认保存待办").proto.disabled
            app.text_area(key="preflight-0-pasted").set_value("").run()
            app.file_uploader(key=f"preflight-0-{MAIN}").set_value([
                ("final-secret.pdf", _pdf(1), "application/pdf"),
            ]).run()
            assert next(button for button in app.button if button.label == "确认保存待办").proto.disabled
            app.chat_input(key="preflight-0-prompt").set_value("我换了同名 PDF，重新核对后准备待办。").run()
            revised = load_submission_task()
            assert revised["report"][SUPPORT] == first_report["report"][SUPPORT]
            assert all(row["status"] == PASS for row in revised["report"][MAIN]["rows"])
            assert revised["todo"]["task"] == "提交前复查：ZIP 内必需文件"
            with pytest.raises(ValueError, match="更新"):
                confirm_submission_todo(first_report)
            next(button for button in app.button if button.label == "确认保存待办").click().run()
            assert not app.exception, app.exception
            assert confirm_submission_todo(revised) == get_extra_todos()[0]["id"]
            assert len(get_extra_todos()) == 1
        finally:
            server.shutdown()
            thread.join()

    assert searches == ["公开课程 ABC 本届 提交要求"]
    assert all("final-secret.pdf" not in json.dumps(request) and "support-secret.zip" not in json.dumps(request)
               for request in calls)
    errors = [message["content"] for request in calls for message in request["messages"] if message["role"] == "tool"]
    assert any("rules[0].kind" in content for content in errors)
    assert any("逐字" in content for content in errors)
    assert any("未开放" in content for content in errors)


@pytest.mark.parametrize("surface", ["dashboard", "agent"])
def test_requirement_ocr_follows_current_vision_provider(tmp_data_file, monkeypatch, surface):
    calls = []

    def remote(_image, model):
        calls.append(model.model)
        return f"{model.model}: Submit a report."

    def local(_image):
        calls.append("local")
        return "Offline: Submit a report."

    monkeypatch.setattr(submission_task, "transcribe_requirement_image", remote)
    monkeypatch.setattr(submission_check, "transcribe_requirement_image", remote)
    monkeypatch.setattr(submission_documents, "_local_ocr", local)
    monkeypatch.setattr(task_runtime, "chat_agent", lambda *_: ("收到要求。", []))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"))
    app.session_state["chat_provider"] = ModelSettings.parse("http://127.0.0.1:1/v1", "fixture", "")
    app.session_state["vision_provider"] = ModelSettings("https://preview.example/v1", "fixture-A", "fake")
    app.run()
    if surface == "agent":
        app.segmented_control(key="agent_workspace_mode").select("提交前检查").run()
    image = BytesIO()
    Image.new("RGB", (10, 10)).save(image, "PNG")
    app.file_uploader(key="preflight-0-requirement" if surface == "agent" else "submission_requirement_file").set_value(
        ("rules.png", image.getvalue(), "image/png")
    ).run()
    check_label = "允许视觉模型识别截图或扫描页" if surface == "agent" else "用已配置的视觉模型识别图片页"
    next(widget for widget in app.checkbox if widget.label == check_label).check().run()

    def read():
        if surface == "agent":
            app.chat_input(key="preflight-0-prompt").set_value("读取要求。").run()
        else:
            next(button for button in app.button if button.label == "读取原件文字").click().run()

    read()
    app.session_state["vision_provider"] = ModelSettings("https://another.example/v1", "fixture-B", "fake")
    app.run()
    read()
    app.session_state["vision_provider"] = ModelSettings("https://another.example/v1", "fixture-B", "")
    app.run()
    read()

    assert not app.exception, app.exception
    assert calls == ["fixture-A", "fixture-B", "local"]


def test_pdf_limits_distinguish_total_from_body_and_mask_identity_values():
    criteria = parse_rules([{"group": MAIN, "kind": PDF_PAGES, "value": "3"},
                            {"group": MAIN, "kind": BODY_PAGES, "value": "2"},
                            {"group": MAIN, "kind": ANONYMITY, "value": "启用"},
                            {"group": SUPPORT, "kind": ANONYMITY, "value": "启用"}])
    student_id = "2026000007"
    files = {MAIN: [SubmissionFile(f"draft-{student_id}.pdf", _pdf(4, f"Student ID: {student_id}", "Demo Person"))],
             SUPPORT: [SubmissionFile("materials.zip", _zip(f"sources/Demo Person-{student_id}.txt"))]}
    tokens = IdentityTerms(("Demo Person",), (student_id,))
    results = check_submission(criteria, files, body_range=(2, 3), identities=tokens)
    assert [row.status for row in results if row.rule in (PDF_PAGES, BODY_PAGES, ANONYMITY)] == [FAIL, PASS, FAIL, FAIL]
    assert all(student_id not in row.detail and "Demo Person" not in row.detail for row in results)
    assert "第 1 页" in next(row.detail for row in results if row.rule == ANONYMITY and row.group == MAIN)
    missing = check_submission(criteria, files, identities=tokens)
    assert next(row.status for row in missing if row.rule == BODY_PAGES) == REVIEW


def test_requirements_prefer_pdf_text_and_render_image_only_pages_for_ocr():
    layered = extract_requirements("rules.pdf", _pdf(text="Please submit one PDF report under 20 MB."))
    assert layered.text_pages == 1 and layered.ocr_pages == 0 and "20 MB" in layered.text
    scan = BytesIO()
    Image.new("RGB", (180, 100), "white").save(scan, "PDF")
    seen = []

    def ocr(jpeg):
        assert jpeg.startswith(b"\xff\xd8")
        seen.append(jpeg)
        return "只提交一份 PDF。"

    rendered = extract_requirements("scan.pdf", scan.getvalue(), ocr)
    assert rendered.ocr_pages == len(seen) == 1 and rendered.text == "只提交一份 PDF。"
    review = check_submission(parse_rules([{"group": MAIN, "kind": ANONYMITY, "value": "启用"}]),
                              {MAIN: [SubmissionFile("scan.pdf", scan.getvalue())]})
    assert review[0].status == REVIEW and "缺少可读文本" in review[0].detail
