"""Exercise the production wire protocol and the resulting campus records."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread
from types import SimpleNamespace

from agent.harness import MAX_REQUEST_MESSAGE_CHARS, run_turn
from agent.provider import ModelSettings
from modules.chat_engine import chat_agent
from modules.persistence import get_extra_transactions, import_courses
from modules.tools import TOOL_SCHEMAS, execute_tool


def _call(call_id, name, arguments):
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": arguments}}


def test_harness_uses_configured_api_and_rejects_invalid_or_replayed_writes(tmp_data_file):
    expense = '{"item":"验收奶茶","amount":18,"category":"餐饮"}'
    messages = iter([
        {"tool_calls": [_call("invalid", "record_expense", "{"),
                        _call("wrong-shape", "record_water", "[]"),
                        _call("unknown", "unavailable_tool", "{}"),
                        _call("expense", "record_expense", expense)], "reasoning_content": "provider state"},
        {"tool_calls": [_call("expense", "record_expense", expense),
                        _call("repeat", "record_expense", expense),
                        _call("query", "query_finance", "{}")], "reasoning_content": "provider state 2"},
        {"content": "记账完成"},
        {"content": "切换成功"},
    ])
    received = []

    class Provider(BaseHTTPRequestHandler):
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append((self.path, self.headers.get("Authorization"), request))
            message = {"role": "assistant", **next(messages)}
            body = json.dumps({
                "object": "chat.completion", "id": "test", "model": request["model"], "created": 1,
                "choices": [{"index": 0, "message": message,
                             "finish_reason": "tool_calls" if "tool_calls" in message else "stop"}],
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Provider) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            endpoint = f"http://127.0.0.1:{server.server_port}/v1"
            settings = ModelSettings.parse(endpoint, "fixture-tools-1", "first-fixture-key")
            prompt = [{"role": "user", "content": "记一笔奶茶 18 元"}]
            answer, trace = chat_agent(prompt, TOOL_SCHEMAS, execute_tool, settings)
            other_settings = ModelSettings.parse(endpoint, "fixture-tools-2", "second-fixture-key")
            switched, _ = chat_agent(prompt, TOOL_SCHEMAS, execute_tool, other_settings)
        finally:
            server.shutdown()
            worker.join()

    assert answer == "记账完成" and switched == "切换成功"
    assert [r["item"] for r in get_extra_transactions()] == ["验收奶茶"]
    assert [call["name"] for call in trace].count("record_expense") == 3
    assert [message["tool_call_id"] for message in received[1][2]["messages"] if message["role"] == "tool"] == [
        "invalid", "wrong-shape", "unknown", "expense",
    ]
    assert received[1][2]["messages"][1]["reasoning_content"] == "provider state"
    assert received[0][0:2] == ("/v1/chat/completions", "Bearer first-fixture-key")
    assert received[-1][1] == "Bearer second-fixture-key"
    assert received[-1][2]["model"] == "fixture-tools-2"
    assert "first-fixture-key" not in json.dumps(received[0][2])


def test_long_tool_turn_keeps_latest_results_and_wire_pairing(tmp_data_file):
    import_courses([
        {"weekday": "周一", "time": "08:30-09:20", "course": f"实验课 {index}",
         "type": "实验", "location": "教学楼" * 12, "teacher": ""}
        for index in range(120)
    ], source="课表验收样本")
    received = []

    def complete(messages, schemas, remaining):
        received.append(messages.copy())
        round_index = len(received) - 1
        if round_index == 4:
            message = SimpleNamespace(content="课表已查询。", tool_calls=[])
        else:
            calls = [SimpleNamespace(id=f"schedule-{round_index}-{i}",
                                     function=SimpleNamespace(name="query_schedule", arguments='{"day":"周一"}'))
                     for i in range(4)]
            message = SimpleNamespace(content="", tool_calls=calls, reasoning_content=f"provider-state-{round_index}")
        return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="stop")])

    answer, trace = run_turn(complete, [{"role": "user", "content": "查询我的实验课"}], TOOL_SCHEMAS, execute_tool)

    assert answer == "课表已查询。"
    assert len(trace) == 16
    for request in received:
        serialized = json.dumps(request, ensure_ascii=False, separators=(",", ":"))
        assert len(serialized) <= MAX_REQUEST_MESSAGE_CHARS
        expected_ids = [call["id"] for message in request for call in message.get("tool_calls", [])]
        assert [message["tool_call_id"] for message in request if message["role"] == "tool"] == expected_ids
    final = received[-1]
    assert [message["reasoning_content"] for message in final if message["role"] == "assistant"] == [
        f"provider-state-{i}" for i in range(4)
    ]
    results = [message["content"] for message in final if message["role"] == "tool"]
    assert len(results[0]) < len(trace[0]["result"])
    assert results[-4:] == [item["result"] for item in trace[-4:]]
