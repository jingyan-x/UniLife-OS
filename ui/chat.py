from __future__ import annotations

import base64
import io

import streamlit as st

from agent.schemas import GENERAL, VISION, tool_registry
from modules.chat_engine import chat_agent
from modules.persistence import clear_chat_history, load_chat_snapshot, save_chat_history
from modules.tools import TOOL_DISPLAY_NAMES, execute_tool
from modules.vision import using_vision_settings
from prompts.system_prompt import build_system_prompt
from ui.components import ICON_SPARKLES, generate_welcome, render_section_heading, toast_and_rerun
from ui.model_settings import active_chat_settings, active_vision_settings, render_model_settings

_AVATAR_USER = "🧑‍🎓"
_AVATAR_ASSISTANT = "🎓"

_IMAGE_HINT = (
    "\n\n[系统消息：用户已上传图片。请根据用户文字判断：拍小票→record_expense_from_image，"
    "拍课表→import_courses_from_image，拍食物→log_food_calories，拍行李→check_packing_from_image。]"
)


def _ensure_pending_image(uploaded_file) -> None:
    file_bytes = uploaded_file.getvalue()
    file_hash = hash(file_bytes)
    if st.session_state.get("_uploaded_image_hash") == file_hash:
        return

    try:
        from PIL import Image

        img = Image.open(io.BytesIO(file_bytes))
        if img.mode in ("RGBA", "P", "LA"):
            img = img.convert("RGB")
        img.thumbnail((1024, 1024))

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=80, optimize=True)
        compressed = buf.getvalue()

        st.session_state.pending_image_b64 = base64.b64encode(compressed).decode("ascii")
        st.session_state.pending_image_preview = compressed
        st.session_state._uploaded_image_hash = file_hash
    except Exception as exc:
        _clear_pending_image(clear_uploader=False)
        st.error(f"图片处理失败：{type(exc).__name__}: {exc}")


def _clear_pending_image(*, clear_uploader: bool = True) -> None:
    for key in (
        "pending_image_b64",
        "pending_image_preview",
        "_uploaded_image_hash",
    ):
        st.session_state.pop(key, None)
    if clear_uploader:
        st.session_state.pop("chat_image", None)


def clear_general_chat() -> None:
    clear_chat_history()
    _clear_pending_image()


def _render_message_history(chat_container, messages: list[dict]) -> None:
    with chat_container:
        for msg in messages:
            avatar = _AVATAR_ASSISTANT if msg["role"] == "assistant" else _AVATAR_USER
            with st.chat_message(msg["role"], avatar=avatar):
                tool_log = msg.get("tool_log")
                if tool_log:
                    for tc in tool_log:
                        display_name = TOOL_DISPLAY_NAMES.get(tc["name"], tc["name"])
                        with st.expander(f"工具调用 · {display_name}", expanded=False):
                            st.code(tc["result"], language=None)

                preview_b64 = msg.get("_image_preview_b64")
                if preview_b64:
                    st.image(base64.b64decode(preview_b64), width=200)
                elif msg.get("_image_preview"):
                    st.image(msg["_image_preview"], width=200)

                st.markdown(msg["content"])

        if not messages:
            with st.chat_message("assistant", avatar=_AVATAR_ASSISTANT):
                st.markdown(generate_welcome())


def _handle_user_prompt(prompt: str, chat_container, messages: list[dict], revision: str) -> None:
    pending_b64 = st.session_state.get("pending_image_b64")
    pending_preview = st.session_state.get("pending_image_preview")

    with chat_container:
        with st.chat_message("user", avatar=_AVATAR_USER):
            if pending_preview:
                st.image(pending_preview, width=200)
            st.markdown(prompt)

    user_record = {"role": "user", "content": prompt}
    if pending_b64:
        user_record["_image_preview_b64"] = pending_b64
    messages.append(user_record)

    system_prompt = build_system_prompt()
    full_messages = [{"role": "system", "content": system_prompt}]
    last_idx = len(messages) - 1
    for i, msg in enumerate(messages):
        content = msg["content"]
        if i == last_idx and msg["role"] == "user" and pending_b64:
            content += _IMAGE_HINT
        full_messages.append({"role": msg["role"], "content": content})
    scopes = (GENERAL, VISION) if pending_b64 else (GENERAL,)
    tools = tool_registry().select(*scopes)
    schemas = [definition.openai() for definition in tools]
    image_tools = {definition.name for definition in tools if definition.scope == VISION}

    def _exec_with_image(name: str, args: dict) -> str:
        if name in image_tools:
            args = {**args, "image_b64": pending_b64}
        return execute_tool(name, args)

    with chat_container:
        with st.chat_message("assistant", avatar=_AVATAR_ASSISTANT):
            with st.status("正在思考...", expanded=True) as status:
                with using_vision_settings(active_vision_settings()):
                    response_text, tool_log = chat_agent(
                        full_messages, schemas, _exec_with_image, active_chat_settings()
                    )
                if tool_log:
                    for tc in tool_log:
                        display_name = TOOL_DISPLAY_NAMES.get(tc["name"], tc["name"])
                        status.update(label=f"调用工具：{display_name}")
                        with st.expander(f"工具调用 · {display_name}", expanded=False):
                            st.code(tc["result"], language=None)
                status.update(label="完成", state="complete", expanded=False)
            st.markdown(response_text)

    msg_record = {"role": "assistant", "content": response_text}
    if tool_log:
        msg_record["tool_log"] = tool_log
    messages.append(msg_record)
    saved = save_chat_history(messages, expected_revision=revision)

    if pending_b64:
        _clear_pending_image()
    if not saved:
        toast_and_rerun("通用对话已在另一处更新，本轮消息未写入历史。", "ℹ️")


def _render_image_upload() -> None:
    has_pending = bool(st.session_state.get("pending_image_b64"))
    label = "📷 已就绪：1 张图片（点击展开预览或更换）" if has_pending else "📷 上传图片（小票/课表/食物/行李）"

    with st.expander(label, expanded=has_pending):
        uploaded = st.file_uploader(
            "选择图片或从相册选取（支持 jpg/jpeg/png）",
            type=["jpg", "jpeg", "png"],
            key="chat_image",
            label_visibility="collapsed",
        )
        if uploaded is not None:
            _ensure_pending_image(uploaded)
        else:
            _clear_pending_image(clear_uploader=False)

        preview = st.session_state.get("pending_image_preview")
        if preview:
            cols = st.columns([3, 1])
            with cols[0]:
                st.image(preview, width=200, caption="已就绪，发送文字时会一起处理")
            with cols[1]:
                if st.button("清除", key="clear_pending_btn", width="stretch"):
                    _clear_pending_image()
                    st.rerun()


def render_chat_tab() -> None:
    from agent.planning_tasks import PLANNING_MODES
    from ui.planning_tasks import render_planning_task

    render_section_heading("AI 对话", ICON_SPARKLES, "chat-heading")
    mode = st.segmented_control("任务入口", ("通用对话", "提交前检查", *PLANNING_MODES), default="通用对话",
                                key="agent_workspace_mode", label_visibility="collapsed")
    render_model_settings()
    if mode == "提交前检查":
        from ui.submission_task import render_submission_task

        render_submission_task()
        return
    if mode in PLANNING_MODES:
        render_planning_task(mode)
        return

    with st.container(key="chat-content"):
        _render_general_chat()


def _render_general_chat() -> None:
    messages, revision = load_chat_snapshot()
    has_conversation = any(item["role"] == "user" for item in messages)
    chat_container = st.container(
        key="chat-transcript", height=440 if has_conversation else "content", border=False,
    )
    _render_message_history(chat_container, messages)

    if not active_chat_settings().api_key:
        st.chat_input("请先配置对话模型 API", key="general-chat-prompt", disabled=True)
        return

    _render_image_upload()
    pending = st.session_state.get("pending_image_b64")
    placeholder = (
        "图片已就绪，告诉我你想做什么（例如「帮我记账」「导入这周课表」）"
        if pending
        else "直接说出你要做的事，例如：今天有什么课、帮我记一笔奶茶 18 元、分析这个月花销"
    )

    prompt = st.chat_input(placeholder, key="general-chat-prompt")
    if prompt:
        _handle_user_prompt(prompt, chat_container, messages, revision)
