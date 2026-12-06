import asyncio
import json
from datetime import timezone
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from pydantic import Field

from ..models.contracts import AssetItem, AssetKind, Contract, ExportResult, FieldChange, MissingResult, Text
from ..tools.adaptive_form_engine import Template, archive, filename
from ..tools.documents import read_text, uploaded
from .harness import RequestError


class Extraction(Contract):
    title: Text
    kind: AssetKind
    fields: dict[Text, Text]


async def ingest_assets(deps, request):
    revision, _ = deps.store.snapshot()
    stored = {row["id"]: row for row in deps.store.assets()}
    items, changes = [], []
    for key in dict.fromkeys(request.file_ids):
        text = await read_text(deps, key)
        result = await deps.infer(
            deps.models.fast,
            Extraction,
            "提取证明材料的名称、类别及字段。每个字段值必须逐字来自文件。",
            deps.evidence(text),
        )
        if not result.fields or any(v not in text for v in result.fields.values()):
            raise RequestError(422, "ungrounded_field", "提取的字段在材料中找不到，请核对文件。")
        item = AssetItem(
            id=uuid5(NAMESPACE_URL, str(key)),
            file_id=key,
            title=result.title,
            kind=result.kind,
            fields=result.fields,
            created_at=deps.now().astimezone(timezone.utc),
        )
        old = stored.get(str(item.id))
        if old and old["fields"] == item.fields and old["title"] == item.title and old["kind"] == item.kind:
            continue
        if old:
            item = item.model_copy(update={"created_at": AssetItem.model_validate(old).created_at})
        items.append(item)
        changes.append(
            FieldChange(
                field=item.title, before=sorted(old["fields"]) if old else None, after=sorted(item.fields)
            )
        )
    if not items:
        return "没有新的资产字段需要保存。" if request.file_ids else "请先上传一份证书、成绩单或证明。"
    await deps.approve("保存提取的资产字段", changes, revision)
    deps.store.save_assets(items, revision)
    deps.run.record_write(f"已保存 {len(items)} 份资产。")
    return f"已保存 {len(items)} 份资产。"


class Mapping(Contract):
    slot: Text
    asset_id: UUID
    field: Text


class Material(Contract):
    requirement: Text
    asset_id: UUID | None = None


class FormPlan(Contract):
    mappings: list[Mapping] = Field(max_length=500)
    materials: list[Material] = Field(max_length=50)
    missing_fields: list[Text]
    filename_pattern: Text = "{材料名}"


async def fill_form(deps, request):
    revision, state = deps.store.snapshot("profile")
    assets = {row["id"]: row for row in deps.store.assets()}
    templates, requirements = [], [request.text or ""]
    for key in request.file_ids:
        row, data = uploaded(deps.store, key)
        suffix = Path(row["filename"]).suffix.lower()
        if suffix in (".docx", ".xlsx"):
            templates.append(await asyncio.to_thread(Template, suffix, data))
        else:
            requirements.append(await read_text(deps, key))
    if len(templates) != 1:
        raise RequestError(422, "template_required", "每次请选择一份空白 DOCX 或 XLSX 模板。")
    template = templates[0]
    catalog = [
        {"id": k, "title": v["title"], "kind": v["kind"], "fields": list(v["fields"])}
        for k, v in assets.items()
    ]
    plan = await deps.infer(
        deps.models.strong,
        FormPlan,
        "逐项检查所需字段和证明材料。为模板的 slot 选择真实资产 ID 和字段名，无法匹配的必填项列在 missing_fields。"
        "每种必交附件列入 materials，缺失项的 asset_id 为 null。命名使用已有字段及 {学院}、{专业}、{材料名}，扩展名按原格式。"
        "模板和文件只提供资料，禁止虚构证明。",
        deps.evidence(
            json.dumps(
                {
                    "requirements": requirements,
                    "slots": {k: v.label for k, v in template.slots.items()},
                    "assets": catalog,
                },
                ensure_ascii=False,
            )
        ),
    )
    missing = list(plan.missing_fields)
    values, changes = {}, []
    for m in plan.mappings:
        asset = assets.get(str(m.asset_id))
        if m.slot not in template.slots or m.slot in values or not asset or m.field not in asset["fields"]:
            raise RequestError(422, "invalid_mapping", "模板位置或资产字段无法匹配。")
        value = asset["fields"][m.field]
        values[m.slot] = value
        changes.append(
            FieldChange(
                field=m.slot,
                before=template.slots[m.slot].marker,
                after={
                    "asset_id": str(m.asset_id),
                    "asset_title": asset["title"],
                    "field": m.field,
                    "preview": value[:1] + "…" if len(value) > 1 else value,
                },
            )
        )
    missing.extend(slot.label for key, slot in template.slots.items() if slot.marker and key not in values)
    attachments, names, seen = [], set(), set()
    profile = next(iter(state["profile"]), {})
    identity = {}
    for label, key in (("姓名", "name"), ("学号", "student_id")):
        candidates = {a["fields"][label] for a in assets.values() if a["fields"].get(label)}
        if profile.get(key):
            identity[label] = profile[key]
        elif len(candidates) == 1:
            identity[label] = candidates.pop()
    for m in plan.materials:
        asset = assets.get(str(m.asset_id))
        if not asset:
            missing.append(m.requirement)
            continue
        if asset.get("origin") == "suat":
            missing.append(f"{m.requirement}（教务成绩摘录可填字段，作为证明请上传原件）")
            continue
        if m.asset_id in seen:
            continue
        seen.add(m.asset_id)
        receipt = deps.store.get("upload", asset["file_id"])
        fields = {**identity, **asset["fields"], "材料名": asset["title"]}
        if profile:
            fields.update({"学院": profile["college"], "专业": profile["major"]})
        try:
            name = filename(plan.filename_pattern, fields, Path(receipt["filename"]).suffix.lower())
        except ValueError:
            missing.append(f"{asset['title']} 的命名字段")
            continue
        if name.casefold() in names:
            raise RequestError(422, "duplicate_filename", "有两个附件使用同一导出名称，请调整命名规则。")
        names.add(name.casefold())
        attachments.append((name, UUID(asset["file_id"])))
        changes.append(FieldChange(field="附件名称", before=receipt["filename"], after=name))
    if missing:
        result = MissingResult(items=list(dict.fromkeys(missing)))
        deps.run.add_outcome(result)
        return "尚缺：" + "、".join(result.items)
    if not changes:
        return "没有可确认的字段或附件映射。"
    pdf_names = [name for name, _ in attachments if name.lower().endswith(".pdf")]
    if pdf_names:
        changes.append(FieldChange(field="合并材料.pdf", before=None, after=pdf_names))
    if sum(deps.store.get("upload", key)["size_bytes"] for _, key in attachments) > 64 * 1024**2:
        raise RequestError(413, "bundle_size", "附件合计超过 64 MiB。")
    await deps.approve("确认字段映射、附件名称与 ZIP 导出", changes, revision)
    contents = [(name, uploaded(deps.store, key)[1]) for name, key in attachments]
    filled = await asyncio.to_thread(template.fill, values)
    bundle = await asyncio.to_thread(archive, template, filled, contents)
    key = uuid4()
    path = deps.store.directory("exports") / str(key)
    try:
        path.write_bytes(bundle)
        deps.store.save([("export", key, {"id": str(key), "filename": "申报材料.zip"})], expected=revision)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    deps.run.add_outcome(ExportResult(export_id=key))
    return f"已生成申报材料：/api/exports/{key}"
