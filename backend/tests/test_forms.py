import json
from datetime import datetime, timezone
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile

import pytest
from app.agents.harness import Models
from app.main import create_app
from app.models.contracts import AgentRequest, AssetItem
from app.storage.local import Store
from docx import Document
from httpx import ASGITransport, AsyncClient
from openpyxl import Workbook, load_workbook
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject


def certificate():
    writer = PdfWriter()
    page = writer.add_blank_page(400, 400)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 10 300 Td (Volunteer: Ada, student 1234) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    result = BytesIO()
    writer.write(result)
    return result.getvalue()


@pytest.mark.anyio
@pytest.mark.parametrize("suffix", [".docx", ".xlsx"])
async def test_upload_to_approved_export(tmp_path, suffix):
    action, asset_id, missing = "asset", None, False

    def respond(messages, info):
        output = info.output_tools[0]
        props = output.parameters_json_schema["properties"]
        if "engine" in props:
            result = {"engine": action}
        elif "fields" in props:
            result = {"title": "志愿证明", "kind": "proof", "fields": {"姓名": "Ada", "学号": "1234"}}
        else:
            slot = "p1:姓名" if suffix == ".docx" else "Sheet!A2"
            result = {
                "mappings": [{"slot": slot, "asset_id": asset_id, "field": "姓名"}],
                "materials": [{"requirement": "志愿证明", "asset_id": None if missing else asset_id}],
                "missing_fields": [],
                "filename_pattern": "{学院}-{学号}-{姓名}-{材料名}",
            }
        return ModelResponse(parts=[ToolCallPart(output.name, result)])

    model = FunctionModel(respond)
    app = create_app(tmp_path, Models(model, model))
    h = app.state.harness
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
        await client.put(
            "/api/profile",
            json={
                "id": str(uuid4()),
                "college": "工学院",
                "grade": "大一",
                "major": "CS",
                "goals": [],
                "daily_energy_budget": 300,
            },
        )
        pdf = certificate()
        upload = await client.post("/api/upload", files={"file": ("proof.pdf", pdf, "application/pdf")})
        assert upload.status_code == 201
        proof = upload.json()["file_id"]

        async def run_action(file_id):
            run = h.start(AgentRequest(request_id=uuid4(), text=action, file_ids=[file_id]))
            events = []
            async for frame in run.stream(0):
                event = json.loads(frame.split(b"data: ")[1])
                events.append(event)
                if event["type"] == "hitl_required":
                    card = event["payload"]
                    if action == "form":
                        assert not h.store.snapshot("export")[1]["export"]
                        assert card["diff"][0]["after"]["field"] == "姓名"
                    response = await client.post(
                        "/api/agent/confirm/" + card["task_id"],
                        json={
                            "run_id": card["run_id"],
                            "revision": card["revision"],
                            "decision": "confirm",
                        },
                    )
                    assert response.status_code == 200
            assert events[-1]["type"] == "done", events
            return events

        await run_action(proof)
        assets = (await client.get("/api/assets")).json()["items"]
        asset_id = assets[0]["id"]
        assert assets[0]["fields"]["姓名"] == "Ada"
        assert json.loads((tmp_path / "assets.json").read_text(encoding="utf8")) == assets
        action = "form"
        template = BytesIO()
        if suffix == ".docx":
            document = Document()
            p = document.add_paragraph()
            p.add_run("Name: {{姓")
            p.add_run("名}}")
            document.save(template)
        else:
            book = Workbook()
            book.active["A1"] = "申请人姓名"
            book.save(template)
        file_id = (
            await client.post("/api/upload", files={"file": ("blank" + suffix, template.getvalue())})
        ).json()["file_id"]
        missing = True
        warning = await run_action(file_id)
        assert not any(e["type"] == "hitl_required" for e in warning)
        assert "尚缺" in next(e["payload"]["text"] for e in warning if e["type"] == "token")
        missing = False
        events = await run_action(file_id)
        download = next(e["payload"]["text"] for e in events if e["type"] == "token").split("：")[-1]
        bundle = ZipFile(BytesIO((await client.get(download)).content))
        assert bundle.read("附件/工学院-1234-Ada-志愿证明.pdf") == pdf
        assert len(PdfReader(BytesIO(bundle.read("合并材料.pdf"))).pages) == 1
        filled = BytesIO(bundle.read("填写结果" + suffix))
        assert (
            Document(filled).paragraphs[0].text == "Name: Ada"
            if suffix == ".docx"
            else load_workbook(filled).active["A2"].value == "Ada"
        )


def test_asset_journal_appends_versions_and_recovers_uncommitted_suffix(tmp_path):
    store = Store(tmp_path)
    item = AssetItem(
        id=uuid4(),
        file_id=uuid4(),
        title="Proof",
        kind="proof",
        fields={"name": "A"},
        created_at=datetime.now(timezone.utc),
    )
    store.save_assets([item], 0)
    path = tmp_path / "assets.json"
    prefix = path.read_bytes()[:-1]
    updated = item.model_copy(update={"fields": {"name": "Ada"}})
    store.save_assets([updated], 1)
    assert path.read_bytes().startswith(prefix + b",")
    assert [row["id"] for row in json.loads(path.read_bytes())] == [str(item.id)] * 2
    committed = path.read_bytes()
    with path.open("r+b") as stream:
        stream.seek(-1, 2)
        stream.write(b',{"partial":')
    assert Store(tmp_path).assets() == [updated.model_dump(mode="json")]
    assert path.read_bytes() == committed
