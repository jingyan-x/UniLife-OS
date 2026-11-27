"""Month-based ledger, budget and import views."""
from datetime import date

import pandas as pd
import streamlit as st

from modules.finance import (
    EXPENSE, EXPENSE_CATEGORIES, INCOME, INCOME_CATEGORIES, MAX_CSV_BYTES, delete_transaction,
    get_finance, import_ledger_csv, ledger_csv, local_today, read_ledger_csv, save_transaction, set_monthly_budget,
)
from ui.components import ICON_CHART, render_empty_state, render_section_heading, toast_and_rerun


def render_finance_view() -> None:
    render_section_heading("财务账本", ICON_CHART, "finance-heading")
    today = local_today()
    month = st.date_input("账本月份", value=today.replace(day=1), help="选择该月任意一天。", key="finance_month").replace(day=1)
    summary = get_finance(month)
    st.caption(f"{summary['month']} · 人民币" + (" · 演示模式，含示例数据" if summary["demo"] else ""))
    with st.container(key="ledger-readings"):
        columns = st.columns(4)
        for column, label, value in zip(columns, ("收入", "支出", "收支净额", "剩余预算"),
                                        (summary["income"], summary["spent"], summary["net"], summary["remaining"])):
            column.metric(label, _yuan(value))
    ledger, budgets, files = st.tabs(["收支流水", "月度与分类预算", "导入导出"])
    with ledger:
        _render_ledger(summary, month)
    with budgets:
        _render_budgets(summary, month)
    with files:
        _render_files(summary)


def _yuan(value) -> str:
    return f"¥{value:,.2f}" if value is not None else "—"


def _visible_rows(rows):
    return [{"日期": row["date"], "类型": row["kind"], "项目": row["item"], "分类": row["category"],
             "金额（元）": row["amount"], "备注": row.get("note", "")} for row in rows]


def _category_choices(rows, kind):
    defaults = EXPENSE_CATEGORIES if kind == EXPENSE else INCOME_CATEGORIES
    return list(dict.fromkeys((*defaults, *(row["category"] for row in rows if row["kind"] == kind))))


def _render_ledger(summary: dict, month: date) -> None:
    original = summary["recent_transactions"]
    left, middle, right = st.columns([2, 1, 1])
    query = left.text_input("搜索流水", placeholder="项目、分类或备注", max_chars=100).strip().casefold()
    kind = middle.selectbox("收支类型", ("全部", EXPENSE, INCOME))
    category = right.selectbox("筛选分类", ("全部", *sorted({row["category"] for row in original})))
    rows = [row for row in original if (kind == "全部" or row["kind"] == kind)
            and (category == "全部" or row["category"] == category)
            and (not query or query in " ".join((row["item"], row["category"], row.get("note", ""))).casefold())]
    if rows:
        st.dataframe(pd.DataFrame(_visible_rows(rows)), hide_index=True, width="stretch",
                     column_config={"金额（元）": st.column_config.NumberColumn(format="%.2f")})
        st.caption(f"显示 {len(rows)} 笔流水。")
    elif original:
        st.info("当前筛选没有流水。")
    else:
        render_empty_state("ledger-spot", "这个月还没有流水", "展开「新增一笔收支」，或在「导入导出」上传账单。")
    with st.expander("新增一笔收支"):
        _transaction_form(original, month)
    editable = {row["id"]: row for row in rows if not row.get("demo")}
    if editable:
        with st.expander("修改或删除流水"):
            selection = st.selectbox("选择要编辑的流水", list(editable), format_func=lambda key:
                                     f"{editable[key]['date']} · {editable[key]['item']} · {_yuan(editable[key]['amount'])} · {key[-4:]}")
            _transaction_form(original, month, editable[selection])
            confirm = st.checkbox("确认删除所选流水", key=f"finance_delete_confirm_{selection}")
            if st.button("删除这笔流水", disabled=not confirm, key=f"finance_delete_{selection}"):
                try:
                    delete_transaction(selection)
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    toast_and_rerun("已删除所选流水。", "💾")


def _transaction_form(rows: list[dict], month: date, record: dict | None = None) -> None:
    row = record or {}
    key = row.get("id", f"new_{month:%Y-%m}")
    today = local_today()
    default_day = date.fromisoformat(row["date"]) if record else today if today.strftime("%Y-%m") == month.strftime("%Y-%m") else min(month, today)
    kind = st.selectbox("流水类型", (EXPENSE, INCOME), index=int(row.get("kind") == INCOME), key=f"finance_kind_{key}")
    allowed_categories = _category_choices(rows, kind)
    preferred = row.get("category")
    with st.form(f"finance_entry_{key}_{kind}", clear_on_submit=record is None):
        left, right = st.columns(2)
        item = left.text_input("项目", value=row.get("item", ""), max_chars=100)
        amount = right.number_input("金额（元）", value=float(row.get("amount", 0)), min_value=0.0,
                                    max_value=1_000_000.0, step=0.01, format="%.2f")
        day = left.date_input("记账日期", value=default_day, max_value=max(today, default_day))
        category = right.selectbox("流水分类", allowed_categories,
                                   index=allowed_categories.index(preferred) if preferred in allowed_categories else 0,
                                   accept_new_options=True)
        note = st.text_input("流水备注", value=row.get("note", ""), max_chars=300)
        if st.form_submit_button("保存流水", type="primary"):
            try:
                saved = save_transaction(item, amount, category, day=day, kind=kind, note=note, record_id=row.get("id"))
            except ValueError as exc:
                st.error(str(exc))
            else:
                toast_and_rerun(f"已保存 {saved['date']} 的{saved['kind']}。", "💾")


def _render_budgets(summary: dict, month: date) -> None:
    if summary["monthly_budget"]:
        st.progress(min(summary["budget_usage_pct"] / 100, 1.0), text=f"月预算使用 {summary['budget_usage_pct']:g}%")
    spent, limits = summary["categories"], summary["category_budgets"]
    categories = list(dict.fromkeys((*limits, *spent)))
    if categories:
        table = []
        for category in categories:
            amount = spent.get(category, 0)
            limit = limits.get(category)
            table.append({"分类": category, "已支出": _yuan(amount), "预算": _yuan(limit),
                          "剩余": _yuan(limit - amount) if limit is not None else "—",
                          "状态": "已超预算" if limit is not None and amount > limit else ""})
        st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
    case = st.selectbox("预算范围", ("本月总预算", "分类预算"), key="finance_budget_scope")
    category = None
    if case == "分类预算":
        choices = list(dict.fromkeys((*EXPENSE_CATEGORIES, *spent, *limits)))
        category = st.selectbox("预算分类", choices, accept_new_options=True)
    prior = limits.get(category) if category else summary["monthly_budget"]
    with st.form(f"finance_limit_{month:%Y-%m}_{category or 'all'}"):
        amount = st.number_input("预算上限（元）", min_value=0.0, max_value=1_000_000.0,
                                 value=float(prior or 0), step=10.0, format="%.2f", help="填 0 可清除该预算。")
        if st.form_submit_button("保存预算上限"):
            try:
                set_monthly_budget(month, amount, category)
            except ValueError as exc:
                st.error(str(exc))
            else:
                toast_and_rerun(f"已更新 {summary['month']} {category or '本月总'}预算。", "💰")


def _render_files(summary: dict) -> None:
    left, right = st.columns(2)
    left.download_button("下载 CSV 模板", ledger_csv([]), "UniLife-流水模板.csv", "text/csv")
    records = [row for row in summary["recent_transactions"] if not row.get("demo")]
    right.download_button("导出当前月流水", ledger_csv(records), f"UniLife-{summary['month']}.csv", "text/csv", disabled=not records)
    st.caption("按模板整理 CSV，类型使用收入或支出。流水号可选，同一来源的流水号应唯一。")
    uploaded = st.file_uploader("导入账单 CSV", type="csv", max_upload_size=MAX_CSV_BYTES // (1024 * 1024))
    if uploaded is None:
        return
    payload = uploaded.getvalue()
    try:
        rows = read_ledger_csv(payload)
    except ValueError as exc:
        st.error(str(exc))
        return
    st.caption(f"待核对 {len(rows)} 笔，预览前 {min(len(rows), 50)} 笔。")
    st.dataframe(pd.DataFrame(_visible_rows(rows[:50])), hide_index=True, width="stretch")
    if st.button("确认导入账单", type="primary"):
        created, skipped = import_ledger_csv(payload)
        toast_and_rerun(f"导入 {created} 笔，跳过 {skipped} 笔重复流水。", "💾")
