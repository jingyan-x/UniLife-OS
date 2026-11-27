"""Submission preflight panel on the existing dashboard."""
from collections import Counter
from dataclasses import asdict
import re

import pandas as pd
import streamlit as st

from agent.provider import provider_error
from agent.submission_rules import extract_rule_draft
from modules.submission_check import (
    FAIL, GROUPS, KINDS, MAIN, MAX_FILE_MB, MAX_FILES_PER_GROUP, NAME, PASS, REVIEW, SUPPORT, TEMPLATES,
    SubmissionFile, check_submission, parse_rules,
)
from modules.submission_documents import MAX_REQUIREMENT_CHARS, MAX_REQUIREMENT_MB, IdentityTerms, extract_requirements
from modules.vision import transcribe_requirement_image
from ui.model_settings import active_chat_settings, active_vision_settings

_CUSTOM_TEMPLATE = "自定义规则"
_RULE_COLUMNS = ("group", "kind", "value", "evidence")


def render_submission_check() -> None:
    with st.expander("交之前检查一下"):
        st.caption("上传要求截图或 PDF，再检查成品的格式、页数、缺件和姓名学号风险。")
        _render_ai_draft()
        template = st.selectbox("检查模板", tuple(TEMPLATES), key="submission_template")
        base_rules = st.session_state.get("submission_draft", ()) if template == _CUSTOM_TEMPLATE else TEMPLATES[template]
        if template == _CUSTOM_TEMPLATE and base_rules:
            st.info("规则草稿已填入。请逐条核对依据，再检查材料。")
        revision = st.session_state.get("submission_draft_revision", 0)
        initial = pd.DataFrame([asdict(rule) for rule in base_rules], columns=_RULE_COLUMNS, dtype="string")
        left, right = st.columns(2)
        with left:
            main = st.file_uploader(MAIN, accept_multiple_files=True, max_upload_size=MAX_FILE_MB,
                                    key="submission_main_files")
        with right:
            support = st.file_uploader(SUPPORT, accept_multiple_files=True, max_upload_size=MAX_FILE_MB,
                                       key="submission_support_files")
        body_range, scan, identities = inspection_options()

        with st.form(f"submission-check-{template}-{revision}"):
            st.caption("数量示例 1 或 1-3。扩展名示例 .pdf, .docx。文件名可用 * 或 ?。ZIP 内文件名或路径用逗号分隔。")
            edited = st.data_editor(
                initial, num_rows="dynamic", hide_index=True, width="stretch",
                column_config={
                    "group": st.column_config.SelectboxColumn("材料组", options=GROUPS, default=MAIN, required=True),
                    "kind": st.column_config.SelectboxColumn("检查项", options=KINDS, required=True),
                    "value": st.column_config.TextColumn("规则", required=True, max_chars=300),
                    "evidence": st.column_config.TextColumn("原文依据（选填）", max_chars=400),
                },
            )
            submitted = st.form_submit_button("开始检查", type="primary")

        if submitted:
            _show_check(edited, {MAIN: main, SUPPORT: support}, body_range, scan, identities)


def inspection_options(prefix: str = "submission") -> tuple[tuple[int, int] | None, bool, IdentityTerms]:
    with st.popover("正文页段与姓名学号检查"):
        st.caption("正文页段用 PDF 阅读器里的实际页号。总页数始终显示。")
        left, right = st.columns(2)
        start = left.number_input("正文起始页", min_value=1, max_value=2000, value=None, key=f"{prefix}_body_start")
        end = right.number_input("正文结束页", min_value=1, max_value=2000, value=None, key=f"{prefix}_body_end")
        scan = st.checkbox("在本次检查中查找姓名和学号", key=f"{prefix}_scan")
        names = st.text_input("要匹配的姓名（可选，逗号分隔）", type="password", max_chars=200, key=f"{prefix}_names")
        ids = st.text_input("要匹配的学号（可选，逗号分隔）", type="password", max_chars=200, key=f"{prefix}_ids")
        st.caption("在本机定位文件名、PDF 可读文字与常用元数据，以及 ZIP 内文件路径。扫描页的正文需要人工确认。")
    tokens = [tuple(part.strip() for part in re.split(r"[,，、]", field) if part.strip()) for field in (names, ids)]
    return (start, end) if start is not None and end is not None else None, scan, IdentityTerms(*tokens)


def _render_ai_draft() -> None:
    with st.popover("从提交要求提取规则"):
        uploaded = st.file_uploader("老师的截图或 PDF", type=["png", "jpg", "jpeg", "webp", "pdf"],
                                    max_upload_size=MAX_REQUIREMENT_MB, key="submission_requirement_file")
        if uploaded is not None:
            vision = active_vision_settings()
            use_vision = st.checkbox("用已配置的视觉模型识别图片页", disabled=not vision.api_key,
                                     help="启用后，图片和 PDF 中需要 OCR 的页面会发给当前视觉模型。")
            if st.button("读取原件文字"):
                try:
                    with st.spinner("正在读取原件…"):
                        reader = (lambda data: transcribe_requirement_image(data, vision)) if use_vision and vision.api_key else None
                        extracted = extract_requirements(uploaded.name, uploaded.getvalue(), reader)
                except ValueError as exc:
                    st.error(str(exc))
                except Exception as exc:
                    st.error(provider_error(exc))
                else:
                    st.session_state["submission_requirement_text"] = extracted.text
                    st.success(f"原件已读入 · 文本层 {extracted.text_pages} 页 · OCR {extracted.ocr_pages} 页")
                    for message in extracted.notices:
                        st.warning(message)
        instructions = st.text_area("提交要求文字（可粘贴或修订）", max_chars=MAX_REQUIREMENT_CHARS,
                                    key="submission_requirement_text")
        st.caption("点击提取会将这段要求文字发送给当前对话模型。")
        settings = active_chat_settings()
        if not settings.api_key:
            st.caption("可在 AI 对话页配置模型，或直接使用模板和手动规则。")
        if st.button("AI 提取规则", disabled=not settings.api_key or not instructions.strip()):
            try:
                with st.spinner("正在提取规则…"):
                    draft = extract_rule_draft(instructions, settings)
            except ValueError as exc:
                st.error(str(exc))
            except Exception as exc:
                st.error(provider_error(exc))
            else:
                st.session_state["submission_draft"] = draft
                st.session_state["submission_draft_revision"] = st.session_state.get("submission_draft_revision", 0) + 1
                st.session_state["submission_template"] = _CUSTOM_TEMPLATE


def _show_check(edited: pd.DataFrame, uploads: dict[str, list], body_range: tuple[int, int] | None,
                scan: bool, identities: IdentityTerms) -> None:
    if any(len(items) > MAX_FILES_PER_GROUP for items in uploads.values()):
        st.error(f"每组最多检查 {MAX_FILES_PER_GROUP} 个文件。")
        return
    try:
        rows = edited.astype(object).where(edited.notna(), None).to_dict("records")
        rules = parse_rules(rows)
    except ValueError as exc:
        st.error(str(exc))
        return
    files = {group: [SubmissionFile(item.name, item.getbuffer()) for item in items] for group, items in uploads.items()}
    results = check_submission(rules, files, body_range=body_range, identities=identities, scan_identities=scan)
    render_submission_report(results, rules)


def render_submission_report(results, rules) -> None:
    count = Counter(item.status for item in results)
    summary = f"{count[PASS]} 项通过 · {count[FAIL]} 项需修改 · {count[REVIEW]} 项待确认"
    if count[FAIL]:
        st.error(summary)
    elif count[REVIEW]:
        st.warning(summary)
    else:
        st.success(summary)
    priority = {FAIL: 0, REVIEW: 1, PASS: 2}
    ordered = sorted(results, key=lambda item: priority[item.status])
    frame = pd.DataFrame([asdict(item) for item in ordered]).rename(columns={
        "status": "结果", "group": "材料组", "rule": "检查项", "detail": "说明", "evidence": "原文依据",
    })
    st.dataframe(frame, hide_index=True, width="stretch")
    failed_names = {item.group for item in ordered if item.rule == NAME and item.status == FAIL}
    for rule in rules:
        if rule.kind == NAME and rule.group in failed_names and not any(ch in rule.value for ch in "*?[]"):
            st.caption(f"{rule.group} · 要求的文件名")
            st.code(rule.value, language=None)
