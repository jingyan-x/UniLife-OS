"""Run one bounded campus-agent turn over Chat Completions."""
from collections.abc import Callable
import json
import logging
from math import isfinite
from time import monotonic

from agent.provider import provider_error

MAX_TOOL_ROUNDS = 5
MAX_TOOL_CALLS = 16
MAX_CONTEXT_MESSAGES = 20
MAX_CONTEXT_CHARS = 24_000
MAX_REQUEST_MESSAGE_CHARS = 32_000
MAX_ARGUMENT_CHARS = 8_000
MAX_TOOL_RESULT_CHARS = 3_000
COMPACT_TOOL_RESULT_CHARS = 500
TURN_SECONDS = 75

logger = logging.getLogger(__name__)


def trim_messages(messages: list[dict], max_messages: int = MAX_CONTEXT_MESSAGES) -> list[dict]:
    """Keep recent complete user turns and the system instructions."""
    system = [msg for msg in messages if msg.get("role") == "system"]
    turns: list[list[dict]] = []
    for msg in messages:
        if msg.get("role") == "user":
            turns.append([msg])
        elif msg.get("role") in {"assistant", "tool"} and turns:
            turns[-1].append(msg)
    kept: list[list[dict]] = []
    count = 0
    remaining = MAX_CONTEXT_CHARS
    for turn in reversed(turns):
        size = sum(len(str(msg.get("content") or "")) for msg in turn)
        if kept and (count + len(turn) > max_messages or size > remaining):
            break
        if size > remaining or len(turn) > max_messages:
            kept.append([{**turn[0], "content": str(turn[0]["content"])[:remaining]}])
            break
        kept.append(turn)
        count += len(turn)
        remaining -= size
    return system + [msg for turn in reversed(kept) for msg in turn]


def run_turn(
    complete: Callable,
    messages: list[dict],
    tools: list[dict],
    execute: Callable[[str, dict], str],
) -> tuple[str, list[dict]]:
    working = trim_messages(messages)
    allowed = {schema["function"]["name"]: schema["function"]["parameters"] for schema in tools}
    trace: list[dict] = []
    completed_calls: dict[str, tuple[str, str, str]] = {}
    completed_actions: dict[tuple[str, str], str] = {}
    deadline = monotonic() + TURN_SECONDS

    for round_index in range(MAX_TOOL_ROUNDS + 1):
        if (remaining := deadline - monotonic()) <= 0:
            return "本轮已达到时间上限。已执行的操作见工具调用记录。", trace
        offered = tools if round_index < MAX_TOOL_ROUNDS and len(trace) < MAX_TOOL_CALLS else []
        request = _request_messages(working)
        if request is None:
            suffix = "已执行的操作见工具调用记录。" if trace else ""
            return "本轮消息达到上下文上限。请缩小查询范围或分两次处理。" + suffix, trace
        try:
            choice = complete(request, offered, remaining).choices[0]
            message = choice.message
        except Exception as exc:
            logger.info("Agent provider failure: %s", type(exc).__name__)
            suffix = " 已执行的操作见工具调用记录。" if trace else ""
            return provider_error(exc) + suffix, trace

        calls = message.tool_calls or []
        if calls and not offered:
            return "本轮已达到工具调用上限。已执行的操作见工具调用记录。", trace
        if not calls:
            answer = message.content or "模型未生成文字回复。"
            if choice.finish_reason == "length":
                answer += "\n\n回复达到长度上限。"
            return answer, trace

        if len(calls) > MAX_TOOL_CALLS:
            return "模型一次请求了过多工具。本批操作未执行。", trace
        ids = [call.id for call in calls]
        if not all(ids) or len(set(ids)) != len(ids):
            return "模型返回了无效的工具调用编号，本次调用未执行。", trace
        assistant = {
            "role": "assistant", "content": message.content or "",
            "tool_calls": [{"id": call.id, "type": "function", "function": {
                "name": call.function.name, "arguments": call.function.arguments,
            }} for call in calls],
        }
        # Some thinking-mode providers require the field on subsequent requests.
        if (reasoning := getattr(message, "reasoning_content", None)) is not None:
            assistant["reasoning_content"] = reasoning
        working.append(assistant)

        for call in calls:
            name, raw = call.function.name, call.function.arguments
            previous = completed_calls.get(call.id)
            if previous:
                result = previous[2] if previous[:2] == (name, raw) else "调用编号已经用于其他操作。"
            elif len(trace) >= MAX_TOOL_CALLS or monotonic() >= deadline:
                result = "工具调用预算已用完，本次操作未执行。"
            else:
                result = _dispatch(name, raw, allowed, execute, completed_actions)
                if len(result) > MAX_TOOL_RESULT_CHARS:
                    result = result[:MAX_TOOL_RESULT_CHARS] + "\n[结果已截断]"
                completed_calls[call.id] = (name, raw, result)
                trace.append({"name": name, "result": result})
            working.append({"role": "tool", "tool_call_id": call.id, "content": result})

    return "本轮已达到工具调用上限。已执行的操作见工具调用记录。", trace


def _message_size(messages: list[dict]) -> int:
    return len(json.dumps(messages, ensure_ascii=False, separators=(",", ":")))


def _request_messages(working: list[dict]) -> list[dict] | None:
    """Bound each model request while keeping tool pairs and provider state intact."""
    if _message_size(working) <= MAX_REQUEST_MESSAGE_CHARS:
        return working

    request = list(working)
    newest_batch = max(
        (index for index, message in enumerate(request) if message.get("tool_calls")), default=len(request),
    )
    if _compact_tool_outputs(request, newest_batch):
        return request

    latest_user = max((index for index, message in enumerate(request) if message.get("role") == "user"), default=0)
    request = [message for message in request[:latest_user] if message.get("role") == "system"] + request[latest_user:]
    if _compact_tool_outputs(request, len(request)):
        return request
    return None


def _compact_tool_outputs(request: list[dict], stop: int) -> bool:
    if _message_size(request) <= MAX_REQUEST_MESSAGE_CHARS:
        return True
    mark = "\n[工具结果已缩短]"
    for index, message in enumerate(request[:stop]):
        content = message.get("content")
        if (message.get("role") == "tool" and isinstance(content, str)
                and len(content) > COMPACT_TOOL_RESULT_CHARS + len(mark)):
            request[index] = {**message, "content": content[:COMPACT_TOOL_RESULT_CHARS] + mark}
            if _message_size(request) <= MAX_REQUEST_MESSAGE_CHARS:
                return True
    return False


def _dispatch(name, raw, allowed, execute, completed_actions) -> str:
    schema = allowed.get(name)
    if schema is None:
        return "当前对话未开放此工具。"
    if not isinstance(raw, str) or len(raw) > MAX_ARGUMENT_CHARS:
        return "工具参数缺失或超过长度限制。"
    try:
        args = json.loads(raw, parse_constant=_reject_json_constant)
    except (ValueError, TypeError, RecursionError):
        return "参数不是有效 JSON，本次操作未执行。"
    if not isinstance(args, dict):
        return "工具参数须为 JSON 对象。"
    if missing := set(schema.get("required", ())) - args.keys():
        return f"缺少参数：{'、'.join(sorted(missing))}。"
    properties = schema.get("properties", {})
    for key, value in args.items():
        if key not in properties:
            return f"未知参数：{key}。"
        field = properties[key]
        if not _matches(value, field):
            return f"参数 {key} 的类型或取值无效。"

    signature = (name, json.dumps(args, sort_keys=True, ensure_ascii=False))
    # Read operations stay fresh after writes. Repeated successful writes are only applied once per turn.
    if signature in completed_actions:
        return "重复调用，沿用上次的工具结果：\n" + completed_actions[signature]
    try:
        result = execute(name, args)
    except Exception as exc:
        logger.warning("Agent tool %s failed: %s", name, type(exc).__name__)
        return "工具执行失败，请检查参数后重试。"
    if not name.startswith("query_") and name != "record_water":
        completed_actions[signature] = result
    return result


def _reject_json_constant(value: str) -> None:
    raise ValueError(value)


def _matches(value, schema: dict) -> bool:
    types = {"string": (str,), "integer": (int,), "number": (float, int),
             "boolean": (bool,), "array": (list,), "object": (dict,)}
    kind = schema.get("type")
    if kind in types and type(value) not in types[kind]:
        return False
    if type(value) is float and not isfinite(value):
        return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    if kind == "array" and "items" in schema:
        return all(_matches(item, schema["items"]) for item in value)
    return True
