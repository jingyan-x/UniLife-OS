from pathlib import Path

from streamlit.testing.v1 import AppTest

from modules.persistence import get_packing_checked
from modules.tools import execute_tool


def test_trip_checkboxes_follow_saved_agent_and_dashboard_changes(tmp_data_file):
    item = "充电宝"
    assert "已创建" in execute_tool("update_travel", {
        "create": True, "trip_name": "第一次旅行", "date": "2099-01-01",
        "budget": 100, "packing_list": [item],
    })
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(app_path), default_timeout=20).run()
    checkbox_key = f"pack_{item}"
    assert not app.checkbox(key=checkbox_key).value

    execute_tool("update_packing", {"item": item, "checked": True})
    app.run()
    assert not app.exception
    assert app.checkbox(key=checkbox_key).value
    assert get_packing_checked() == [item]

    app.checkbox(key=checkbox_key).uncheck().run()
    assert get_packing_checked() == []
    app.checkbox(key=checkbox_key).check().run()
    assert get_packing_checked() == [item]

    execute_tool("update_travel", {"date": "2099-01-02"})
    app.run()
    assert app.checkbox(key=checkbox_key).value
    assert get_packing_checked() == [item]

    assert "已创建" in execute_tool("update_travel", {
        "create": True, "trip_name": "第二次旅行", "date": "2099-02-01",
        "budget": 100, "packing_list": [item],
    })
    app.run()
    assert not app.exception
    assert not app.checkbox(key=checkbox_key).value
    assert get_packing_checked() == []
