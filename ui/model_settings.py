"""Session-local model configuration for the Agent workspace."""
from urllib.parse import urlsplit

import streamlit as st

from agent.provider import DEFAULT_CHAT, DEFAULT_VISION, PROVIDER_PRESETS, ModelSettings, provider_error
from modules.chat_engine import test_chat_connection
from modules.vision import test_vision_connection

_CUSTOM = "自定义 OpenAI 兼容接口"


def active_chat_settings() -> ModelSettings:
    return st.session_state.get("chat_provider", DEFAULT_CHAT)


def active_vision_settings() -> ModelSettings:
    return st.session_state.get("vision_provider", DEFAULT_VISION)


def render_model_settings() -> None:
    with st.container(key="model-settings"), st.expander("模型 API 设置", expanded=not active_chat_settings().api_key):
        st.caption("设置保留在当前会话。对话和工具查询结果由所选对话模型处理，图片由所选图片识别模型处理。")
        target = st.segmented_control(
            "设置对象", ["对话模型", "图片识别模型"], default="对话模型", required=True,
            key="model-target", label_visibility="collapsed",
        )
        is_chat = target == "对话模型"
        state_key = "chat_provider" if is_chat else "vision_provider"
        saved = active_chat_settings() if is_chat else active_vision_settings()
        if saved.api_key:
            st.caption(f"当前模型 · {saved.model}")

        form_id = st.session_state.get("_provider_form_id", 0)
        options = [name for name, preset in PROVIDER_PRESETS.items() if is_chat or preset.vision_model is not None]
        options.append(_CUSTOM)
        saved_provider = _provider_for_endpoint(saved.base_url, options)
        picked = st.selectbox("模型平台", options, index=options.index(saved_provider),
                              key=f"{state_key}_platform_{form_id}")
        preset = PROVIDER_PRESETS.get(picked)
        if picked == saved_provider:
            base_url, default_model = saved.base_url, saved.model
        elif preset:
            base_url = preset.base_url
            default_model = preset.chat_model if is_chat else preset.vision_model or ""
        else:
            base_url, default_model = "", ""
        with st.form(f"{state_key}_form_{form_id}_{options.index(picked)}", border=False):
            address, identifier = st.columns([1.35, 1])
            endpoint = address.text_input("Base URL", value=base_url, placeholder="https://api.openai.com/v1")
            model = identifier.text_input("模型 ID", value=default_model, max_chars=200,
                                          placeholder="填写平台控制台中的模型 ID")
            key = st.text_input("API Key", type="password", max_chars=1000,
                                help="保持同一 Base URL 时，留空会沿用当前密钥。")
            with st.container(horizontal=True, horizontal_alignment="center", key="model-actions"):
                apply = st.form_submit_button("保存模型设置", type="primary")
                test = st.form_submit_button("测试连接")
                reset = st.form_submit_button("恢复默认", type="tertiary")

        if reset:
            st.session_state.pop(state_key, None)
            _refresh_form()
        if apply or test:
            same_endpoint = endpoint.strip().rstrip("/") == saved.base_url.rstrip("/")
            try:
                draft = ModelSettings.parse(endpoint, model, key or (saved.api_key if same_endpoint else ""))
            except ValueError as exc:
                st.error(str(exc))
                return
            if test:
                try:
                    with st.spinner("正在检查模型连接…"):
                        can_use_model = test_chat_connection(draft) if is_chat else test_vision_connection(draft)
                except Exception as exc:
                    st.error(provider_error(exc))
                else:
                    if can_use_model:
                        capability = "工具调用" if is_chat else "图片识别结果"
                        st.success(f"连接成功，模型已返回{capability}。")
                    elif is_chat:
                        st.warning("服务可达，但模型未返回测试工具调用。请确认模型支持 function calling。")
                    else:
                        st.warning("服务可达，但模型未识别出测试图片。请确认模型支持图片输入。")
            else:
                st.session_state[state_key] = draft
                st.toast(f"已保存{target}设置")
                _refresh_form()


def _provider_for_endpoint(base_url: str, options: list[str]) -> str:
    try:
        host = urlsplit(base_url).hostname
    except ValueError:
        return _CUSTOM
    for name, preset in PROVIDER_PRESETS.items():
        if name not in options:
            continue
        if base_url.rstrip("/") == preset.base_url or (
            host == urlsplit(preset.base_url).hostname and name != "Ollama · 本机"
        ):
            return name
    if host and host.endswith(".maas.aliyuncs.com") and "通义千问 · 阿里云百炼" in options:
        return "通义千问 · 阿里云百炼"
    return _CUSTOM


def _refresh_form() -> None:
    st.session_state["_provider_form_id"] = st.session_state.get("_provider_form_id", 0) + 1
    st.rerun()
