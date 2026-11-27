from io import BytesIO
from pathlib import Path
import runpy

from PIL import Image
from streamlit.testing.v1 import AppTest

from agent.provider import ModelSettings
from modules import persistence


def test_demo_reset_cli_keeps_personal_records(tmp_data_file, monkeypatch, capsys):
    monkeypatch.delenv("APP_MODE", raising=False)
    persistence.add_expense("个人记录", 12, "餐饮")
    personal_before = tmp_data_file.read_bytes()

    demo_file = tmp_data_file.with_name("demo_user_data.json")
    with monkeypatch.context() as demo:
        demo.setenv("APP_MODE", "demo")
        demo.setattr(persistence, "DATA_FILE", demo_file)
        persistence.add_expense("演示记录", 5, "餐饮")

    script = Path(__file__).resolve().parents[1] / "tools" / "reset_demo.py"
    runpy.run_path(str(script), run_name="__main__")

    assert tmp_data_file.read_bytes() == personal_before
    assert str(demo_file) in capsys.readouterr().out
    with monkeypatch.context() as demo:
        demo.setattr(persistence, "DATA_FILE", demo_file)
        assert persistence.get_extra_transactions() == []


def test_sidebar_reset_clears_open_demo_conversation(tmp_data_file, monkeypatch):
    monkeypatch.setenv("APP_MODE", "demo")
    monkeypatch.setattr(persistence, "DATA_FILE", tmp_data_file.with_name("demo_user_data.json"))
    old_message = "演示重置前的私有对话"
    persistence.save_chat_history([{"role": "user", "content": old_message}])

    app_file = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(app_file)).run()
    assert not app.exception
    assert any(message.value == old_message for message in app.markdown)

    next(button for button in app.sidebar.button if "一键重置 demo 数据" in button.label).click().run()

    assert not app.exception
    assert all(message.value != old_message for message in app.markdown)
    assert persistence.load_chat_history() == []


def test_sidebar_demo_reset_clears_unsent_data_and_keeps_models(tmp_data_file, monkeypatch):
    monkeypatch.setenv("APP_MODE", "demo")
    monkeypatch.setattr(persistence, "DATA_FILE", tmp_data_file.with_name("demo_user_data.json"))
    provider = ModelSettings.parse("http://127.0.0.1:1/v1", "fixture", "")
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"))
    app.session_state["chat_provider"] = provider
    app.session_state["vision_provider"] = provider
    app.run()

    image = BytesIO()
    Image.new("RGB", (10, 10)).save(image, "PNG")
    app.file_uploader(key="chat_image").set_value(("before-reset.png", image.getvalue(), "image/png")).run()
    app.text_area(key="submission_requirement_text").set_value("旧材料要求").run()
    assert app.session_state["pending_image_b64"]
    assert app.text_area(key="submission_requirement_text").value == "旧材料要求"

    next(button for button in app.sidebar.button if "一键重置 demo 数据" in button.label).click().run()

    assert not app.exception, app.exception
    assert "pending_image_b64" not in app.session_state
    assert app.file_uploader(key="chat_image").value is None
    assert app.text_area(key="submission_requirement_text").value == ""
    assert app.session_state["chat_provider"] == provider
    assert app.session_state["vision_provider"] == provider
