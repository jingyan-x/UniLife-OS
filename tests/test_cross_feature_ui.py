from pathlib import Path

from streamlit.testing.v1 import AppTest

from modules.persistence import add_todo, get_todo_overrides
from modules.tools import execute_tool


def _render_app():
    return AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()


def test_sidebar_reflects_agent_todo_toggle_without_overwriting_it(tmp_data_file):
    todo_id = add_todo("侧栏动作验收", "2099-12-31")["id"]
    key = f"todo_{todo_id}"
    app = _render_app()
    assert not app.sidebar.checkbox(key=key).value

    execute_tool("toggle_todo", {"task_id": todo_id})
    app.run()

    assert not app.exception, app.exception
    assert app.sidebar.checkbox(key=key).value
    assert get_todo_overrides()[str(todo_id)] is True
    app.sidebar.checkbox(key=key).uncheck().run()
    assert get_todo_overrides()[str(todo_id)] is False
    app.sidebar.checkbox(key=key).check().run()
    assert get_todo_overrides()[str(todo_id)] is True


def test_switching_tasks_keeps_fitness_form_local_to_the_session(tmp_data_file):
    app = _render_app()
    app.segmented_control(key="agent_workspace_mode").select("健身与三餐").run()
    app.checkbox(key="plan-eligible").check()
    app.number_input(key="plan-weight").set_value(76.0)
    app.number_input(key="plan-target").set_value(1850).run()
    app.segmented_control(key="agent_workspace_mode").select("约时间").run()
    app.segmented_control(key="agent_workspace_mode").select("健身与三餐").run()

    assert not app.exception, app.exception
    assert app.checkbox(key="plan-eligible").value
    assert app.number_input(key="plan-weight").value == 76.0
    assert app.number_input(key="plan-target").value == 1850
    personal = _render_app()
    personal.segmented_control(key="agent_workspace_mode").select("健身与三餐").run()
    assert personal.number_input(key="plan-weight").value is None
