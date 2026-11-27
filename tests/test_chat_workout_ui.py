from io import BytesIO
from pathlib import Path

from PIL import Image
from streamlit.testing.v1 import AppTest

from agent.provider import ModelSettings
from modules.fitness import get_health
from modules.persistence import clear_chat_history, load_chat_history, save_chat_history
from modules.tools import execute_tool
from ui import chat


def _render_app() -> AppTest:
    return AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=40).run()


def test_rejected_replacement_does_not_send_old_image(tmp_data_file, monkeypatch):
    model_calls = []

    def fake_agent(messages, schemas, _execute, _settings):
        model_calls.append((messages, schemas))
        return "Fixture reply", []

    monkeypatch.setattr(chat, "chat_agent", fake_agent)
    app = _render_app()
    app.session_state["chat_provider"] = ModelSettings.parse("http://127.0.0.1:1/v1", "fixture", "")
    app.run()

    image = BytesIO()
    Image.new("RGB", (10, 10)).save(image, format="PNG")
    app.file_uploader(key="chat_image").set_value(("previous.png", image.getvalue(), "image/png")).run()
    assert app.session_state["pending_image_b64"]

    app.file_uploader(key="chat_image").set_value(("corrupt.png", b"not a PNG", "image/png")).run()
    assert any("图片处理失败" in error.value for error in app.error)
    app.chat_input[0].set_value("本轮只发文字").run()

    assert not app.exception
    assert len(model_calls) == 1
    messages, schemas = model_calls[0]
    assert messages[-1] == {"role": "user", "content": "本轮只发文字"}
    assert "record_expense_from_image" not in {schema["function"]["name"] for schema in schemas}


def test_cleared_history_cannot_return_from_an_open_chat(tmp_data_file, monkeypatch):
    calls = []

    def fake_agent(messages, *args):
        calls.append(messages)
        return "回复", []

    monkeypatch.setattr(chat, "chat_agent", fake_agent)
    save_chat_history([{"role": "user", "content": "已清除的消息"}])
    app = _render_app()
    app.session_state["chat_provider"] = ModelSettings.parse("http://127.0.0.1:1/v1", "fixture", "")
    app.run()
    assert any(item.value == "已清除的消息" for item in app.markdown)

    clear_chat_history()
    app.chat_input[0].set_value("新的消息").run()

    assert not app.exception, app.exception
    assert [item["content"] for item in calls[0] if item["role"] == "user"] == ["新的消息"]
    assert [item["content"] for item in load_chat_history()] == ["新的消息", "回复"]


def test_clear_during_empty_chat_turn_invalidates_save(tmp_data_file, monkeypatch):
    def fake_agent(*args):
        clear_chat_history()
        return "清除后的回复", []

    monkeypatch.setattr(chat, "chat_agent", fake_agent)
    app = _render_app()
    app.session_state["chat_provider"] = ModelSettings.parse("http://127.0.0.1:1/v1", "fixture", "")
    app.run()
    app.chat_input[0].set_value("开始时的消息").run()

    assert not app.exception, app.exception
    assert load_chat_history() == []


def test_sidebar_clear_general_chat_clears_unsent_attachment(tmp_data_file):
    app = _render_app()
    app.session_state["chat_provider"] = ModelSettings.parse("http://127.0.0.1:1/v1", "fixture", "")
    app.run()
    image = BytesIO()
    Image.new("RGB", (10, 10)).save(image, "PNG")
    app.file_uploader(key="chat_image").set_value(("unsent.png", image.getvalue(), "image/png")).run()
    assert app.session_state["pending_image_b64"]

    next(button for button in app.sidebar.button if "清除通用对话" in button.label).click().run()

    assert not app.exception, app.exception
    assert "pending_image_b64" not in app.session_state
    assert app.file_uploader(key="chat_image").value is None


def test_next_text_prompt_is_delivered_after_image_turn(tmp_data_file, monkeypatch):
    calls = []

    def fake_agent(messages, schemas, *args):
        calls.append((messages[-1]["content"], {item["function"]["name"] for item in schemas}))
        return "收到。", []

    monkeypatch.setattr(chat, "chat_agent", fake_agent)
    app = _render_app()
    app.session_state["chat_provider"] = ModelSettings.parse("http://127.0.0.1:1/v1", "fixture", "")
    app.run()
    image = BytesIO()
    Image.new("RGB", (10, 10)).save(image, "PNG")
    app.file_uploader(key="chat_image").set_value(("sent.png", image.getvalue(), "image/png")).run()
    app.chat_input[0].set_value("图片轮次").run()
    app.chat_input[0].set_value("纯文字轮次").run()

    assert not app.exception, app.exception
    assert len(calls) == 2
    assert "record_expense_from_image" in calls[0][1]
    assert calls[1][0] == "纯文字轮次"
    assert "record_expense_from_image" not in calls[1][1]


def test_workout_with_integer_distance_opens_for_editing(tmp_data_file, monkeypatch):
    monkeypatch.delenv("APP_MODE", raising=False)
    result = execute_tool("record_exercise", {"sport": "跑步", "minutes": 19, "distance_km": 3})
    assert "已记录" in result

    app = _render_app()
    assert not app.exception
    distance = next(widget for widget in app.number_input if widget.label.startswith("距离") and widget.value == 3)
    assert type(distance.value) is float
    next(widget for widget in app.number_input if widget.label == "训练分钟" and widget.value == 19).set_value(24)
    [button for button in app.button if button.label == "保存训练"][-1].click().run()

    assert not app.exception
    workouts = get_health()["week_workouts"]
    assert [(row["minutes"], row["distance_km"]) for row in workouts] == [(24, 3)]
