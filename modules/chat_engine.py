"""UniLife's Chat Completions adapter for the agent harness."""
from collections.abc import Callable

from agent.harness import run_turn, trim_messages  # trim_messages is also a public entry point
from agent.provider import DEFAULT_CHAT, ModelSettings, provider_error


def chat_agent(
    messages: list[dict], tools: list[dict], execute_tool_fn: Callable[[str, dict], str],
    settings: ModelSettings = DEFAULT_CHAT,
) -> tuple[str, list[dict]]:
    if not settings.api_key:
        return "请先在 AI 对话页的「模型 API 设置」中配置模型。", []

    try:
        with settings.connect() as client:
            def complete(messages, tools, remaining):
                options = {"tools": tools} if tools else {}
                return client.chat.completions.create(
                    model=settings.model, messages=messages, timeout=min(25, remaining),
                    **settings.completion_limit(2048), **options,
                )

            return run_turn(complete, messages, tools, execute_tool_fn)
    except Exception as exc:
        return provider_error(exc), []


def test_chat_connection(settings: ModelSettings) -> bool:
    """Check that the configured Chat Completions model accepts a tool schema."""
    with settings.connect() as client:
        response = client.chat.completions.create(
            model=settings.model,
            messages=[{"role": "user", "content": "Call the connection_check tool now."}],
            tools=[{"type": "function", "function": {
                "name": "connection_check", "description": "Verify the model connection.",
                "parameters": {"type": "object", "properties": {}},
            }}],
            **settings.completion_limit(1024),
        )
    return any(call.function.name == "connection_check"
               for call in (response.choices[0].message.tool_calls or []))
