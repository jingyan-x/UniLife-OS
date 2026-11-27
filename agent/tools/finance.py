"""Finance tools over the same ledger used by the dashboard."""
from __future__ import annotations

from datetime import date
import re

from agent.tools._validators import validate_amount, validate_non_empty_str
from modules.finance import (
    EXPENSE, EXPENSE_CATEGORIES, INCOME, INCOME_CATEGORIES, get_finance, local_today, save_transaction,
    set_monthly_budget,
)


SCHEMAS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "query_finance",
            "description": "查询指定月份的收入、支出、预算和最近流水。未指定时查当前月。",
            "parameters": {
                "type": "object",
                "properties": {
                    "month": {"type": "string", "description": "可选月份 YYYY-MM"},
                    "category": {
                        "type": "string",
                        "description": "可选，筛选特定消费类别，如 '餐饮'、'交通'、'购物'、'学习用品'、'娱乐'、'其他'。",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "record_expense",
            "description": "记录一笔新的消费。用户告诉你花了什么、多少钱时调用此工具。",
            "parameters": {
                "type": "object",
                "properties": {
                    "item": {"type": "string", "description": "消费项目名称，如 '奶茶'、'教材'"},
                    "amount": {"type": "number", "description": "消费金额（元）"},
                    "category": {
                        "type": "string",
                        "description": "消费类别",
                        "enum": list(EXPENSE_CATEGORIES),
                    },
                    "date": {"type": "string", "description": "可选，记账日期 YYYY-MM-DD"},
                    "note": {"type": "string", "description": "可选备注"},
                },
                "required": ["item", "amount", "category"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "record_income",
            "description": "记录生活费、兼职、助学金、报销等收入。",
            "parameters": {"type": "object", "properties": {
                "item": {"type": "string", "description": "收入项目"},
                "amount": {"type": "number", "description": "收入金额（元）"},
                "category": {"type": "string", "enum": list(INCOME_CATEGORIES), "description": "收入分类"},
                "date": {"type": "string", "description": "可选日期 YYYY-MM-DD"},
                "note": {"type": "string", "description": "可选备注"},
            }, "required": ["item", "amount", "category"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_budget",
            "description": "设置某月总支出预算，或指定支出分类的预算。",
            "parameters": {
                "type": "object",
                "properties": {
                    "amount": {"type": "number", "description": "预算金额（元）"},
                    "month": {"type": "string", "description": "可选月份 YYYY-MM，默认为本月"},
                    "category": {"type": "string", "description": "可选支出分类，省略则设置总预算"},
                },
                "required": ["amount"],
            },
        },
    },
]

DISPLAY_NAMES: dict[str, str] = {
    "query_finance": "查询财务数据",
    "record_expense": "记录消费",
    "record_income": "记录收入",
    "set_budget": "设置预算",
}


def _month(value: str | None) -> date:
    if value is None:
        return local_today()
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}", value):
        raise ValueError("月份须为 YYYY-MM。")
    try:
        return date.fromisoformat(value + "-01")
    except ValueError as exc:
        raise ValueError("月份须为有效的 YYYY-MM。") from exc


def _exec_query_finance(args: dict) -> str:
    try:
        finance = get_finance(_month(args.get("month")))
    except ValueError as exc:
        return str(exc)
    category = args.get("category")
    prefix = "演示数据 · " if finance["demo"] else ""

    if category:
        amount = finance["categories"].get(category, 0)
        txns = [t for t in finance["recent_transactions"] if t["kind"] == EXPENSE and t["category"] == category]
        lines = [f"{prefix}{finance['month']} 【{category}】支出 ¥{amount:.2f}。"]
        if category in finance["category_budgets"]:
            lines.append(f"分类预算 ¥{finance['category_budgets'][category]:.2f}。")
        if txns:
            lines.append("相关消费记录：")
            for t in txns[:8]:
                lines.append(f"- {t['date']} {t['item']} ¥{t['amount']:.1f}")
        return "\n".join(lines)

    lines = [f"{prefix}{finance['month']} 财务概况：",
             f"- 收入 ¥{finance['income']:.2f} · 支出 ¥{finance['spent']:.2f} · 收支净额 ¥{finance['net']:.2f}"]
    if finance["monthly_budget"] is not None:
        lines.append(f"- 月预算 ¥{finance['monthly_budget']:.2f} · 剩余额度 ¥{finance['remaining']:.2f}")
    else:
        lines.append("- 月预算尚未设置。")
    for cat, amount in finance["categories"].items():
        limit = finance["category_budgets"].get(cat)
        suffix = f" / 预算 ¥{limit:.2f}" if limit is not None else ""
        lines.append(f"- {cat}: ¥{amount:.2f}{suffix}")
    if not finance["recent_transactions"]:
        lines.append("该月暂无流水。")
    for t in finance["recent_transactions"][:10]:
        lines.append(f"- {t['date']} {t['kind']} {t['item']} ¥{t['amount']:.2f}（{t['category']}）")
    return "\n".join(lines)


def _exec_record_expense(args: dict) -> str:
    return _record_transaction(args, EXPENSE)


def _exec_record_income(args: dict) -> str:
    return _record_transaction(args, INCOME)


def _record_transaction(args: dict, kind: str) -> str:
    item = args["item"]
    if (err := validate_non_empty_str(item, "消费项目" if kind == EXPENSE else "收入项目")):
        return err
    amount = args["amount"]
    if (err := validate_amount(amount)):
        return err
    try:
        record = save_transaction(item, amount, args["category"], kind=kind, day=args.get("date"), note=args.get("note", ""))
    except ValueError as exc:
        return str(exc)
    label = "消费" if kind == EXPENSE else "收入"
    return f"已记录{label}：{record['item']} ¥{record['amount']:.2f}（{record['category']}），记录日期 {record['date']}。"


def _exec_set_budget(args: dict) -> str:
    amount = args["amount"]
    if (err := validate_amount(amount)):
        return err
    try:
        month = _month(args.get("month"))
        category = args.get("category")
        set_monthly_budget(month, amount, category)
    except ValueError as exc:
        return str(exc)
    return f"已将 {month:%Y-%m} {category or '总'}预算设置为 ¥{amount:.2f}。"


def register(schemas: list, display_names: dict, registry: dict) -> None:
    schemas.extend(SCHEMAS)
    display_names.update(DISPLAY_NAMES)
    registry.update({
        "query_finance": _exec_query_finance,
        "record_expense": _exec_record_expense,
        "record_income": _exec_record_income,
        "set_budget": _exec_set_budget,
    })
