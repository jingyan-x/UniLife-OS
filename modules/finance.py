"""Personal CNY ledger, monthly budgets and bounded CSV imports."""
from __future__ import annotations

from base64 import b64decode, b64encode
from calendar import monthrange
from collections import defaultdict
import csv
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from hashlib import sha256
from io import StringIO
import os
import re
from uuid import uuid4

from modules.persistence import category_icon, edit_user_data, load_user_data
from modules.schedule_import import CAMPUS_TZ
from modules.seed_data import build_finance_seed

EXPENSE = "支出"
INCOME = "收入"
EXPENSE_CATEGORIES = ("餐饮", "交通", "购物", "学习用品", "娱乐", "运动健康", "住宿", "其他")
INCOME_CATEGORIES = ("生活费", "助学金", "兼职", "报销", "其他")
CSV_COLUMNS = ("日期", "类型", "项目", "分类", "金额", "流水号", "备注")
CSV_RECEIPT_ENCODING = "流水号编码"
MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_CSV_ROWS = 4000


def money_cents(amount, *, allow_zero: bool = False) -> int:
    try:
        raw = str(amount).strip()
        if "," in raw and not re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d{1,2})?", raw):
            raise ValueError
        value = Decimal(raw.replace(",", ""))
        if value.is_finite() and 0 <= value <= 1_000_000:
            cents = value * 100
            if cents == int(cents) and (allow_zero or cents > 0):
                return int(cents)
    except (InvalidOperation, ValueError):
        pass
    raise ValueError("金额须为有效的人民币金额，最多两位小数。")


def local_today() -> date:
    return datetime.now(CAMPUS_TZ).date()


def _transaction(item, amount, category, day, kind, note) -> dict:
    if not isinstance(item, str) or not 1 <= len(item.strip()) <= 100:
        raise ValueError("项目名称须为 1–100 字。")
    if not isinstance(category, str) or not 1 <= len(category.strip()) <= 32:
        raise ValueError("分类须为 1–32 字。")
    if not isinstance(note, str) or len(note) > 300 or kind not in (EXPENSE, INCOME):
        raise ValueError("选择收入或支出，备注最多 300 字。")
    if day is None:
        day = local_today()
    elif isinstance(day, datetime):
        day = day.date()
    elif not isinstance(day, date):
        try:
            day = date.fromisoformat(day)
        except (ValueError, TypeError) as exc:
            raise ValueError("日期须为 YYYY-MM-DD。") from exc
    if day > local_today():
        raise ValueError("已发生流水只能记录今天或过去的日期。")
    return {"date": day.isoformat(), "item": item.strip(), "amount": money_cents(amount) / 100,
            "kind": kind, "category": category.strip(), "note": note.strip(),
            "icon": category_icon(category.strip()) if kind == EXPENSE else "💰"}


def save_transaction(item, amount, category, *, day=None, kind=EXPENSE, note="", record_id=None) -> dict:
    record = _transaction(item, amount, category, day, kind, note)
    with edit_user_data() as data:
        transactions = data["extra_transactions"]
        if record_id is None:
            record["id"] = uuid4().hex
            transactions.insert(0, record)
        else:
            stored = next((row for row in transactions if row.get("id") == record_id), None)
            if stored is None:
                raise ValueError("找不到要修改的流水，请刷新后重试。")
            stored.update(record)
            record = dict(stored)
    return record


def delete_transaction(record_id: str) -> None:
    with edit_user_data() as data:
        rows = data["extra_transactions"]
        for index, row in enumerate(rows):
            if row.get("id") == record_id:
                rows.pop(index)
                return
        raise ValueError("这笔流水已经不存在。")


def set_monthly_budget(month: date, amount, category: str | None = None) -> None:
    cents = money_cents(amount, allow_zero=True)
    key = month.strftime("%Y-%m")
    if category is not None and (not category.strip() or len(category.strip()) > 32):
        raise ValueError("预算分类须为 1–32 字。")
    with edit_user_data() as data:
        if category is None:
            data["monthly_budgets"][key] = cents
        else:
            limits = data["category_budgets"].setdefault(key, {})
            if cents:
                limits[category.strip()] = cents
            else:
                limits.pop(category.strip(), None)


def get_finance(month: date | None = None, *, data: dict | None = None) -> dict:
    today = local_today()
    month = month or today
    month_key = month.strftime("%Y-%m")
    data = load_user_data() if data is None else data
    rows = []
    for row in data["extra_transactions"]:
        if not isinstance(row, dict) or not str(row.get("date", "")).startswith(month_key + "-"):
            continue
        try:
            amount = Decimal(str(row["amount"])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            cents = money_cents(amount, allow_zero=True)
        except (KeyError, InvalidOperation, ValueError):
            continue
        rows.append({**row, "amount": cents / 100, "kind": row.get("kind", EXPENSE)})
    demo = os.getenv("APP_MODE", "").lower() == "demo"
    if demo and month_key == today.strftime("%Y-%m"):
        for index, row in enumerate(build_finance_seed(today)[2]):
            if row["date"].startswith(month_key + "-"):
                rows.append({**row, "kind": EXPENSE, "id": f"demo-{index}", "demo": True})
    rows.sort(key=lambda row: row["date"], reverse=True)

    spending = defaultdict(int)
    income = 0
    for row in rows:
        cents = money_cents(row["amount"], allow_zero=True)
        if row["kind"] == INCOME:
            income += cents
        else:
            spending[row["category"]] += cents
    spent = sum(spending.values())
    budget = data["monthly_budgets"].get(month_key)
    if budget is None:
        legacy = data.get("monthly_budget")
        budget = (money_cents(Decimal(str(legacy)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), allow_zero=True)
                  if legacy is not None else (200_000 if demo else 0))
    remaining = budget - spent if budget else None
    days = monthrange(month.year, month.month)[1]
    current = month_key == today.strftime("%Y-%m")
    days_left = days - today.day + 1 if current else 0
    limits = data["category_budgets"].get(month_key, {})
    return {
        "month": month_key, "demo": demo,
        "monthly_budget": budget / 100 if budget else None,
        "spent": spent / 100, "income": income / 100, "net": (income - spent) / 100,
        "remaining": remaining / 100 if remaining is not None else None,
        "budget_usage_pct": round(spent / budget * 100, 1) if budget else 0.0,
        "daily_avg_spent": round(spent / (today.day if current else days) / 100, 2),
        "days_left_in_month": days_left,
        "suggested_daily": round(max(remaining, 0) / days_left / 100, 2) if remaining is not None and days_left else None,
        "categories": {category: cents / 100 for category, cents in sorted(spending.items(), key=lambda pair: -pair[1])},
        "category_budgets": {category: cents / 100 for category, cents in limits.items()},
        "recent_transactions": rows,
    }


def month_cash_plan(today: date, balance, bills: list, expected_income: list, summary: dict) -> dict:
    """Compare cash-flow timelines and compute a daily amount feasible on every day."""
    days = monthrange(today.year, today.month)[1] - today.day + 1
    cash = money_cents(balance, allow_zero=True)
    flows = []
    for items in (bills, expected_income):
        if len(items) > 20:
            raise ValueError("固定支出与预计收入各最多 20 笔。")
        daily = defaultdict(int)
        for item in items:
            if not isinstance(item, dict) or set(item) != {"date", "amount"}:
                raise ValueError("每笔预计款项须包含 date 与 amount。")
            try:
                day = date.fromisoformat(item["date"])
                offset = (day - today).days
                if item["date"] != day.isoformat() or not 0 <= offset < days:
                    raise ValueError
            except (TypeError, ValueError) as exc:
                raise ValueError("预计款项日期须在今天至本月底。") from exc
            daily[offset] += money_cents(item["amount"])
        flows.append(daily)
    outflow, incoming = flows

    def simulate(include_expected: bool) -> dict:
        current = cash
        daily_limit = cash
        pinch = None
        for offset in range(days):
            # An uncertain deposit on the date of a bill only helps from the following day.
            current -= outflow[offset]
            if pinch is None and current < 0:
                pinch = (today + timedelta(days=offset)).isoformat()
            daily_limit = min(daily_limit, current // (offset + 1))
            if include_expected:
                current += incoming[offset]
        return {"daily_cents": max(0, daily_limit), "fixed_cost_shortfall_on": pinch,
                "month_end_before_flexible_cents": current}

    baseline = simulate(False)
    with_income = simulate(True)
    spent = money_cents(summary["spent"], allow_zero=True)
    fixed = sum(outflow.values())
    return {"month": summary["month"], "as_of": today.isoformat(), "days": days,
            "balance_cents": cash, "spent_cents": spent, "fixed_cents": fixed,
            "expected_income_cents": sum(incoming.values()),
            "existing_budget_cents": money_cents(summary["monthly_budget"] or 0, allow_zero=True),
            "categories": [[name, total] for name, total in list(summary["categories"].items())[:5]],
            "baseline": baseline, "with_income": with_income}


def read_ledger_csv(payload: bytes) -> list[dict]:
    if not 0 < len(payload) <= MAX_CSV_BYTES:
        raise ValueError("请上传 2 MB 以内的 CSV。")
    try:
        source = payload.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            source = payload.decode("gb18030")
        except UnicodeDecodeError as exc:
            raise ValueError("CSV 须使用 UTF-8 或 GB18030 编码。") from exc
    reader = csv.DictReader(StringIO(source), strict=True)
    rows = []
    digest = sha256(payload).hexdigest()
    try:
        headers = reader.fieldnames or []
        if not set(CSV_COLUMNS[:5]).issubset(headers) or len(headers) != len(set(headers)):
            raise ValueError("CSV 须包含互不重复的日期、类型、项目、分类、金额列。可下载模板。")
        for index, row in enumerate(reader, 2):
            if len(rows) >= MAX_CSV_ROWS:
                raise ValueError(f"单次可导入 {MAX_CSV_ROWS} 笔流水。")
            if None in row or any(row.get(column) is None for column in CSV_COLUMNS[:5]):
                raise ValueError(f"第 {index} 行列数不完整。")
            try:
                record = _transaction(row["项目"], row["金额"], row["分类"], row["日期"].strip(),
                                      row["类型"].strip(), row.get("备注") or "")
                external = _read_receipt_id(row)
            except ValueError as exc:
                raise ValueError(f"第 {index} 行：{exc}") from exc
            record["import_key"] = f"receipt:{external}" if external else f"file:{digest}:{index}"
            rows.append(record)
    except csv.Error as exc:
        raise ValueError("CSV 格式不完整，请用模板重新保存。") from exc
    if not rows:
        raise ValueError("CSV 没有流水。")
    return rows


def _read_receipt_id(row: dict) -> str:
    visible = (row.get("流水号") or "").strip()
    encoded = (row.get(CSV_RECEIPT_ENCODING) or "").strip()
    if not encoded:
        return visible
    try:
        if not encoded.startswith("v1:"):
            raise ValueError
        original = b64decode(encoded[3:], validate=True).decode("utf-8")
        if not original or _csv_literal(original).strip() != visible:
            raise ValueError
        return original
    except (ValueError, UnicodeError) as exc:
        raise ValueError("流水号编码与导出字段不一致。") from exc


def import_ledger_csv(payload: bytes) -> tuple[int, int]:
    rows = read_ledger_csv(payload)
    with edit_user_data() as data:
        existing = set()
        for row in data["extra_transactions"]:
            if not isinstance(row, dict):
                continue
            existing.add(row.get("import_key"))
            if row.get("id"):
                existing.add(f"receipt:{row['id']}")
        created = 0
        for row in rows:
            key = row["import_key"]
            if key not in existing:
                data["extra_transactions"].insert(0, {**row, "id": uuid4().hex})
                existing.add(key)
                created += 1
    return created, len(rows) - created


def _ledger_receipt_id(row: dict) -> str:
    source = row.get("import_key")
    if isinstance(source, str) and source.startswith("receipt:"):
        return source.removeprefix("receipt:")
    return str(row["id"])


def _csv_literal(value: str) -> str:
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def ledger_csv(rows: list[dict]) -> bytes:
    stream = StringIO()
    writer = csv.writer(stream)
    writer.writerow((*CSV_COLUMNS, CSV_RECEIPT_ENCODING))

    for row in rows:
        receipt = _ledger_receipt_id(row)
        visible = _csv_literal(receipt)
        encoded = "v1:" + b64encode(receipt.encode()).decode() if visible != receipt else ""
        writer.writerow((row["date"], row["kind"], _csv_literal(row["item"]), _csv_literal(row["category"]),
                         f"{row['amount']:.2f}", visible, _csv_literal(row.get("note", "")), encoded))
    return stream.getvalue().encode("utf-8-sig")
