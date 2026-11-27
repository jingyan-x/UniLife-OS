"""Conversation entry point for the submission preflight task."""
from hashlib import sha256
import os

import streamlit as st

from agent.provider import provider_error
from agent.submission_task import (
    clear_submission_task, confirm_submission_todo, load_submission_task,
    report_matches, run_submission_task, submission_results,
)
from modules.submission_check import GROUPS, MAX_FILE_MB, SubmissionFile, SubmissionRule
from modules.submission_documents import MAX_REQUIREMENT_CHARS, MAX_REQUIREMENT_MB, extract_requirements
from modules.vision import transcribe_requirement_image
from ui.model_settings import active_chat_settings, active_vision_settings
from ui.submission_check import inspection_options, render_submission_report


def render_submission_task() -> None:
    task = load_submission_task()
    epoch = st.session_state.get("preflight_epoch", 0)
    key = f"preflight-{epoch}"
    st.caption("上传老师或竞赛的要求和待交文件，再告诉 Agent 要检查什么。重新打开页面后可继续本任务。")
    with st.expander("要求来源与待交文件", expanded=not task.get("report")):
        requirement = st.file_uploader(
            "老师的截图或 PDF", type=["png", "jpg", "jpeg", "webp", "pdf"],
            max_upload_size=MAX_REQUIREMENT_MB, key=f"{key}-requirement",
        )
        pasted = st.text_area("或粘贴提交要求", max_chars=MAX_REQUIREMENT_CHARS, key=f"{key}-pasted")
        vision = active_vision_settings()
        use_vision = st.checkbox(
            "允许视觉模型识别截图或扫描页", disabled=not vision.api_key, key=f"{key}-vision",
        )
        public_topic = st.text_input(
            "公开课程或赛事名称（选填）", max_chars=180, key=f"{key}-public",
            disabled=not os.getenv("TAVILY_API_KEY", "").strip(),
            help="填写即允许将此公开主题发给独立的搜索服务。",
        )
        if not os.getenv("TAVILY_API_KEY", "").strip():
            st.caption("配置 TAVILY_API_KEY 后可查公开通知。上传和粘贴始终可用。")
        files = {}
        for group, column in zip(GROUPS, st.columns(2)):
            uploads = column.file_uploader(group, accept_multiple_files=True, max_upload_size=MAX_FILE_MB,
                                           key=f"{key}-{group}")
            files[group] = [SubmissionFile(item.name, item.getbuffer()) for item in uploads]
        st.caption("发送后，提交要求和对话会由当前模型处理。待交文件与姓名学号匹配在本机执行。"
                   "任务保存来源、规则与报告。文件本体在刷新或重新打开后可能需要补传。")
    body_range, scan, identities = inspection_options(key)
    pasted = pasted.strip()
    ocr_model = vision if use_vision and vision.api_key else None
    ocr_source = "local"
    if ocr_model is not None:
        ocr_source = sha256(f"{ocr_model.base_url}\n{ocr_model.model}".encode()).hexdigest()
    upload_key = (f"{sha256(requirement.getbuffer()).hexdigest()}:{ocr_source}"
                  if requirement is not None and not pasted else None)
    sources = task.get("sources", {}).values()
    new_requirement = (
        bool(pasted) and not any(item["kind"] == "local" and item["text"] == pasted for item in sources)
        or bool(upload_key) and not any(item.get("upload") == upload_key for item in sources)
    )

    for entry in task.get("dialogue", ()):
        with st.chat_message(entry["role"]):
            st.text(entry["content"])

    if task.get("sources"):
        _render_rules(task)
    if task.get("report"):
        current = not new_requirement and report_matches(task, files, body_range, scan, identities)
        if not current:
            st.info("这是上一次检查报告。请带齐当前要求、材料和检查选项，再让 Agent 复查。")
        render_submission_report(submission_results(task), [SubmissionRule(**row) for row in task["rules"]])
        _render_todo(task, current)

    settings = active_chat_settings()
    prompt = st.chat_input(
        "例如：检查我这份报告，发现问题就准备一个周五前的待办",
        key=f"{key}-prompt", disabled=not settings.api_key, max_chars=2000,
    )
    if prompt:
        try:
            with st.spinner("正在处理检查任务…"):
                source = _read_source(requirement, pasted, upload_key, ocr_model) if new_requirement else None
                run_submission_task(task, prompt, files, settings, source=source, public_topic=public_topic,
                                    body_range=body_range, scan=scan, identities=identities)
        except ValueError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(provider_error(exc))
        else:
            st.rerun()
    if task and st.button("结束此任务并清空草稿", key=f"{key}-clear"):
        try:
            clear_submission_task(task)
        except ValueError as exc:
            st.error(str(exc))
        else:
            st.session_state["preflight_epoch"] = epoch + 1
            st.rerun()


def _read_source(requirement, pasted, upload_key, vision):
    if pasted:
        return {"kind": "local", "label": "粘贴的提交要求", "text": pasted}
    reader = (lambda data: transcribe_requirement_image(data, vision)) if vision is not None else None
    extracted = extract_requirements(requirement.name, requirement.getvalue(), reader)
    return {"kind": "local", "label": requirement.name[:150], "text": extracted.text,
            "upload": upload_key, "notices": list(extracted.notices)}


def _render_rules(task: dict) -> None:
    active = task.get("rule_source")
    with st.expander("规则草稿与原文依据", expanded=not task.get("report")):
        for key, source in task["sources"].items():
            st.text(("用于本次检查 · " if key == active else "备选 · ") + source["label"])
            if url := source.get("url"):
                st.link_button("打开来源原文", url)
            for message in source.get("notices", ()):
                st.warning(message)
        if task["rules"]:
            st.dataframe([{"材料组": row["group"], "检查项": row["kind"], "规则": row["value"], "原文依据": row["evidence"]}
                          for row in task["rules"]], width="stretch", hide_index=True)


def _render_todo(task: dict, current: bool) -> None:
    draft = task.get("todo")
    if not draft:
        return
    st.text(f"{draft['task']} · {draft['deadline']}")
    if "saved_id" in draft:
        st.success(f"已保存待办 #{draft['saved_id']}。")
    elif st.button("确认保存待办", type="primary", disabled=not current):
        try:
            confirm_submission_todo(task)
        except ValueError as exc:
            st.error(str(exc))
        else:
            st.rerun()
