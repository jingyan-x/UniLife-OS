"""Shared tool schemas, dialogue projection and optimistic task revisions."""
import json
from uuid import uuid4

from modules.chat_engine import chat_agent


def tool_schema(name, description, properties=None, required=()):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties or {}, "required": list(required)},
    }}


def new_task() -> dict:
    return {"id": uuid4().hex, "revision": 0, "dialogue": []}


def require_current(current: dict, expected: dict) -> None:
    if (current.get("id"), current.get("revision")) != (expected.get("id"), expected.get("revision")):
        raise ValueError("任务已在其他页面更新，请刷新后继续。")


def run_dialogue(task, prompt, instructions, context, tools, execute, settings) -> None:
    system = instructions + "\n当前任务资料：" + json.dumps(context, ensure_ascii=False)
    history = [*task["dialogue"], {"role": "user", "content": prompt[:2000]}]
    response, _ = chat_agent([{"role": "system", "content": system}, *history], tools, execute, settings)
    task["dialogue"] = (history + [{"role": "assistant", "content": response[:3000]}])[-12:]
    task["revision"] += 1
