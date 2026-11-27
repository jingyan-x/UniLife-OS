from datetime import timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from modules import persistence
from modules.finance import get_finance, import_ledger_csv, ledger_csv, local_today, save_transaction, set_monthly_budget
from modules.fitness import get_health, record_daily_metrics, save_training_goals, save_workout
from modules.tools import execute_tool
from proactive.rules import check_budget_risk, check_sleep_short


def test_demo_water_checkins_advance_same_total_in_sidebar_and_agent(tmp_data_file, monkeypatch):
    monkeypatch.setenv("APP_MODE", "demo")
    starting_cups = get_health()["water_cups"]
    app_file = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(app_file)).run()
    app.sidebar.button(key="sidebar-water-checkin").click().run()
    assert not app.exception
    assert get_health()["water_cups"] == starting_cups + 1

    result = execute_tool("record_water", {})
    assert f"{starting_cups + 2} 杯" in result
    app.run()
    assert any(metric.label == "喝水" and metric.value.startswith(f"{starting_cups + 2}/")
               for metric in app.sidebar.metric)


def test_quick_exercise_respects_existing_detailed_training(tmp_data_file, monkeypatch):
    monkeypatch.delenv("APP_MODE", raising=False)
    save_workout("跑步", 30)
    app_file = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(str(app_file)).run()
    assert app.sidebar.button(key="sidebar-activity-checkin").disabled

    result = execute_tool("record_exercise", {})
    assert "不用重复打卡" in result
    assert persistence.get_exercise_weekly()["count"] == 0
    assert len(get_health()["workouts"]) == 1


def test_month_ledger_reads_legacy_records_and_uses_real_budget(tmp_data_file, monkeypatch):
    monkeypatch.delenv("APP_MODE", raising=False)
    today = local_today()
    previous = today.replace(day=1) - timedelta(days=1)
    data = persistence.load_user_data()
    data["extra_transactions"] = [
        {"date": today.isoformat(), "item": "旧消费", "amount": 32.185, "category": "餐饮", "icon": "🍜"},
        {"date": previous.isoformat(), "item": "上月消费", "amount": 120, "category": "购物", "icon": "🛍️"},
    ]
    persistence.save_user_data(data)
    old_id = get_finance()["recent_transactions"][0]["id"]
    assert get_finance()["spent"] == 32.19
    assert get_finance(previous)["spent"] == 120
    assert get_finance()["remaining"] is None
    assert check_budget_risk() == []

    assert "已记录收入" in execute_tool("record_income", {"item": "生活费", "amount": 300, "category": "生活费"})
    set_monthly_budget(today, 30)
    set_monthly_budget(today, 25, "餐饮")
    assert get_finance()["remaining"] == -2.19 and check_budget_risk()
    save_transaction("已更正消费", 20.15, "餐饮", record_id=old_id)
    summary = get_finance()
    assert (summary["spent"], summary["income"], summary["net"], summary["remaining"]) == (20.15, 300, 279.85, 9.85)
    assert summary["category_budgets"] == {"餐饮": 25.0}
    assert check_budget_risk() == []
    assert "上月消费" in execute_tool("query_finance", {"month": previous.strftime("%Y-%m")})


def test_csv_validates_all_rows_then_deduplicates_without_merging_legitimate_twins(tmp_data_file, monkeypatch):
    monkeypatch.delenv("APP_MODE", raising=False)
    today = local_today()
    heading = "日期,类型,项目,分类,金额,流水号,备注\n"
    repeated = f"{today},支出,奶茶,餐饮,12.35,,\n"
    payload = (heading + repeated + repeated).encode()
    assert import_ledger_csv(payload) == (2, 0)
    assert import_ledger_csv(payload) == (0, 2)
    assert import_ledger_csv(ledger_csv(get_finance()["recent_transactions"])) == (0, 2)
    with pytest.raises(ValueError, match="第 3 行"):
        import_ledger_csv((heading + repeated + f"{today},支出,零食,餐饮,1.999,,\n").encode())
    with pytest.raises(ValueError, match="CSV 格式不完整"):
        import_ledger_csv(b'"unfinished\n')
    assert get_finance()["spent"] == 24.70


def test_csv_keeps_the_source_receipt_when_moved_between_ledgers(tmp_data_file, monkeypatch):
    monkeypatch.delenv("APP_MODE", raising=False)
    today = local_today()
    save_transaction("午饭", 12, "餐饮")
    external = (f"日期,类型,项目,分类,金额,流水号,备注\n{today},支出,饮料,餐饮,5,=external-id,\n").encode()
    assert import_ledger_csv(external) == (1, 0)
    original = ledger_csv(get_finance()["recent_transactions"])
    assert ",'=external-id," in original.decode("utf-8-sig")

    monkeypatch.setattr(persistence, "DATA_FILE", tmp_data_file.with_name("other_ledger.json"))
    assert import_ledger_csv(original) == (2, 0)
    assert import_ledger_csv(original) == (0, 2)
    assert import_ledger_csv(external) == (0, 1)
    returned = ledger_csv(get_finance()["recent_transactions"])

    monkeypatch.setattr(persistence, "DATA_FILE", tmp_data_file)
    assert import_ledger_csv(returned) == (0, 2)
    assert get_finance()["spent"] == 17
    distinct = external.replace(b"=external-id", b"'=external-id")
    assert import_ledger_csv(distinct) == (1, 0)
    assert get_finance()["spent"] == 22


def test_training_tracks_sessions_and_keeps_missing_measurements_unknown(tmp_data_file, monkeypatch):
    monkeypatch.delenv("APP_MODE", raising=False)
    today = local_today()
    assert get_health()["today_steps"] is None and get_health()["sleep_hours"] is None
    record_daily_metrics(today - timedelta(days=1), sleep=6, steps=4500)
    assert check_sleep_short() == []

    assert persistence.log_exercise()
    assert "已记录" in execute_tool("record_exercise", {"sport": "跑步", "minutes": 30, "distance_km": 5})
    exercise = save_workout("力量训练", 20, day=today)
    save_training_goals(2, 100, 5000)
    health = get_health()
    assert (health["exercise_this_week"], len(health["week_workouts"]), health["week_minutes"]) == (1, 2, 50)
    assert health["week_distance_km"] == 5
    assert health["history"][1]["sleep"] == 6
    assert health["today_steps"] is None and health["exercise_target_miss_streak"] == 0
    save_workout("力量训练", 35, day=today, record_id=exercise["id"])
    assert get_health()["week_minutes"] == 65


def test_dashboard_finance_import_and_training_form_update_actual_views(tmp_data_file, monkeypatch):
    monkeypatch.delenv("APP_MODE", raising=False)
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=40).run()
    assert not app.exception, app.exception
    today = local_today()
    content = f"日期,类型,项目,分类,金额\n{today},支出,食堂验收,餐饮,16.80\n".encode()
    next(item for item in app.file_uploader if item.label == "导入账单 CSV").set_value(("receipt.csv", content, "text/csv")).run()
    assert not persistence.get_extra_transactions()
    next(item for item in app.button if item.label == "确认导入账单").click().run()
    assert get_finance()["spent"] == 16.80
    next(item for item in app.number_input if item.label == "训练分钟").set_value(25)
    next(item for item in app.button if item.label == "保存训练").click().run()
    assert not app.exception, app.exception
    assert get_health()["week_minutes"] == 25
    assert any(item.label == "记录时长" and item.value == "25 分钟" for item in app.metric)
