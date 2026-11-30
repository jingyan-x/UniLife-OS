from __future__ import annotations

from collections.abc import Callable
import html as html_mod
from datetime import datetime

import streamlit as st

from ui.model_settings import active_chat_settings
from modules.persistence import load_user_data
from modules.schedule_import import CAMPUS_TZ, WEEKDAYS
from modules.mock_data import (
    build_context_summary,
    get_alerts,
    get_finance,
    get_health,
    get_today_schedule,
    get_todos,
)


ICON_SPARKLES = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" '
    'viewBox="0 0 24 24" aria-hidden="true">'
    '<g fill="none" stroke="currentColor" stroke-linecap="round" '
    'stroke-linejoin="round" stroke-width="2">'
    '<path fill="currentColor" d="M11.017 2.814a1 1 0 0 1 1.966 0'
    'l1.051 5.558a2 2 0 0 0 1.594 1.594l5.558 1.051a1 1 0 0 1 '
    '0 1.966l-5.558 1.051a2 2 0 0 0-1.594 1.594l-1.051 5.558'
    'a1 1 0 0 1-1.966 0l-1.051-5.558a2 2 0 0 0-1.594-1.594'
    'l-5.558-1.051a1 1 0 0 1 0-1.966l5.558-1.051a2 2 0 0 0 '
    '1.594-1.594zM20 2v4m2-2h-4"/>'
    '<circle fill="currentColor" cx="4" cy="20" r="2"/></g></svg>'
)
ICON_CHART = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" '
    'viewBox="0 0 24 24" aria-hidden="true">'
    '<g fill="none" stroke="currentColor" stroke-linecap="round" '
    'stroke-linejoin="round" stroke-width="2">'
    '<path fill="currentColor" d="M3 3v16a2 2 0 0 0 2 2h16"/>'
    '<path fill="currentColor" d="m19 9l-5 5l-4-4l-3 3"/></g></svg>'
)
ICON_CAP = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" '
    'viewBox="0 0 24 24" aria-hidden="true">'
    '<g fill="none" stroke="currentColor" stroke-linecap="round" '
    'stroke-linejoin="round" stroke-width="2">'
    '<path fill="currentColor" d="M21.42 10.922a1 1 0 0 0-.019-1.838'
    'L12.83 5.18a2 2 0 0 0-1.66 0L2.6 9.08a1 1 0 0 0 0 '
    '1.832l8.57 3.908a2 2 0 0 0 1.66 0zM22 10v6"/>'
    '<path fill="currentColor" d="M6 12.5V16a6 3 0 0 0 12 0v-3.5"/>'
    '</g></svg>'
)


def toast_and_rerun(msg: str, icon: str = "✅") -> None:
    # st.toast 会被 st.rerun 清除，先暂存到 session_state。
    st.session_state._pending_toast = (msg, icon)
    st.rerun()


def apply_pending_toast() -> None:
    if "_pending_toast" in st.session_state:
        msg, icon = st.session_state._pending_toast
        st.toast(msg, icon=icon)
        del st.session_state._pending_toast


def render_saved_checkbox(label: str, *, key: str, checked: bool, on_change: Callable[[bool], None]) -> None:
    """Hydrate from saved data and write only in response to a user toggle."""
    st.session_state[key] = checked
    st.checkbox(label, key=key, on_change=lambda: on_change(st.session_state[key]))


def section_heading_html(
    title: str,
    icon_svg: str = "",
    class_name: str = "",
) -> str:
    safe_title = html_mod.escape(title)
    safe_class = html_mod.escape(class_name)
    icon = f'<span class="section-icon">{icon_svg}</span>' if icon_svg else ""
    return (
        f'<div class="section-heading {safe_class}">'
        f'{icon}<h2 class="section-title">{safe_title}</h2>'
        '</div>'
    )


def render_section_heading(
    title: str,
    icon_svg: str = "",
    class_name: str = "",
) -> None:
    st.markdown(
        section_heading_html(title, icon_svg, class_name),
        unsafe_allow_html=True,
    )


def render_empty_state(asset: str, title: str, guidance: str) -> None:
    st.markdown(
        '<figure class="workspace-empty">'
        f'<img src="./app/static/{html_mod.escape(asset)}.webp" alt="" width="176" height="176" loading="lazy">'
        '<figcaption>'
        f'<strong>{html_mod.escape(title)}</strong><p>{html_mod.escape(guidance)}</p>'
        '</figcaption></figure>',
        unsafe_allow_html=True,
    )


def alert_card_html(severity: str, icon: str, title: str, message: str) -> str:
    safe_severity = html_mod.escape(severity if severity in {"high", "medium", "low"} else "low")
    safe_icon = html_mod.escape(icon or "🔔")
    safe_title = html_mod.escape(title)
    safe_message = html_mod.escape(message)
    severity_label = {"high": "紧急", "medium": "警告", "low": "提醒"}.get(
        safe_severity, "提醒"
    )
    return (
        f'<div class="alert-card alert-card-{safe_severity}">'
        '<div class="alert-card-head">'
        f'<span class="alert-severity-badge">{severity_label}</span>'
        '</div>'
        '<div class="alert-card-content">'
        f'<span class="alert-card-icon">{safe_icon}</span>'
        '<div class="alert-card-body">'
        f'<h4>{safe_title}</h4>'
        f'<p>{safe_message}</p>'
        '</div>'
        '</div>'
        '</div>'
    )


def travel_item_html(
    icon: str,
    time_str: str,
    activity: str,
    location: str,
    cost_str: str,
) -> str:
    safe_icon = html_mod.escape(icon)
    safe_time = html_mod.escape(time_str)
    safe_activity = html_mod.escape(activity)
    safe_location = html_mod.escape(location)
    safe_cost = html_mod.escape(cost_str)
    return (
        '<div class="travel-item">'
        f'<div class="travel-time">{safe_icon} {safe_time}</div>'
        f'<div class="travel-main">{safe_activity}</div>'
        f'<div class="travel-meta">📍 {safe_location} · 💵 {safe_cost}</div>'
        '</div>'
    )


def _hero_metrics() -> list[tuple[str, str, str, str, float]]:
    courses = get_today_schedule()
    pending = [todo for todo in get_todos() if not todo["done"]]
    finance = get_finance()
    health = get_health()
    balance = finance["remaining"]
    budget_note = f"{'超出' if balance < 0 else '剩余'} ¥{abs(balance):,.2f}" if balance is not None else "未设月预算"
    usage = finance["budget_usage_pct"]
    water, target = health["water_cups"], health["water_goal"]
    first_slot = f"首节 {courses[0]['time']}" if courses else "今天没有已记录课程"
    return [
        ("schedule", "今日课程", f"{len(courses)} 节", first_slot, 0),
        ("tasks", "待完成", f"{len(pending)} 项", "待办事项", 0),
        ("budget", "预算使用", f"{usage:g}%" if finance["monthly_budget"] else "—", budget_note, usage),
        ("water", "今日喝水", f"{water}/{target} 杯",
         f"还差 {target - water} 杯" if water < target else "已达目标", 100 * water / target if target else 0),
    ]


def _hero_metric_tile(kind: str, label: str, value: str, note: str, progress: float) -> str:
    safe_label = html_mod.escape(label)
    safe_value = html_mod.escape(value)
    safe_note = html_mod.escape(note)
    return (
        '<div class="hero-metric">'
        f'<dt class="hero-metric-label">{safe_label}</dt>'
        '<dd class="hero-metric-reading">'
        f'<strong class="hero-metric-value">{safe_value}</strong>'
        f'<small class="hero-metric-note">{safe_note}</small>'
        f'<span class="hero-mark hero-mark--{kind}" style="--reading: {min(max(progress, 0), 100):g}%"'
        ' aria-hidden="true"></span>'
        '</dd>'
        '</div>'
    )


def render_header() -> None:
    metrics_html = "".join(_hero_metric_tile(*item) for item in _hero_metrics())
    today = datetime.now(CAMPUS_TZ).date()
    day_label = f"{today.month}月{today.day}日 {WEEKDAYS[today.weekday()]}"
    configured = bool(active_chat_settings().api_key)
    ai_state = "AI 已配置" if configured else "离线模式"
    status_class = "is-online" if configured else "is-offline"
    st.markdown(
        '<section class="main-header" aria-labelledby="workspace-title">'
        '<div class="hero-masthead">'
        '<div class="hero-copy">'
        '<h1 class="hero-title" id="workspace-title" translate="no">UniLife OS</h1>'
        '<p class="hero-desc">查课表、记账、排计划。<br>告诉 AI 你想完成什么。</p>'
        '<div class="hero-meta">'
        f'<time datetime="{today.isoformat()}">{day_label}</time>'
        f'<div class="hero-status {status_class}">'
        '<span class="hero-status-dot"></span>'
        f'{html_mod.escape(ai_state)}'
        '</div>'
        '</div>'
        '</div>'
        '<div class="hero-art" aria-hidden="true">'
        '<span class="hero-ring"></span>'
        '<img class="hero-companion" src="./app/static/campus-companion.webp" width="480" height="480"'
        ' alt="" decoding="async" fetchpriority="high">'
        '</div>'
        '</div>'
        f'<dl class="hero-metrics" aria-label="今日概览">{metrics_html}</dl>'
        '</section>',
        unsafe_allow_html=True,
    )


def _alert_card_with_action(alert: dict, index: int) -> None:
    severity = alert.get("severity", "low")
    message = alert.get("message", "")
    suggestion = alert.get("suggested_action", "")
    card = alert_card_html(severity, alert.get("icon", "🔔"), alert.get("title", ""), message)
    st.markdown(card, unsafe_allow_html=True)

    safe_suggestion = html_mod.escape(suggestion)
    if safe_suggestion:
        suggestion_html = f'<div class="alert-suggestion">👉 {safe_suggestion}</div>'
    else:
        suggestion_html = '<div class="alert-suggestion is-empty">&nbsp;</div>'
    st.markdown(suggestion_html, unsafe_allow_html=True)

    key = alert.get("dedupe_key") or f"alert_{index}"
    if st.button("标为已读", key=f"ack_{key}_{index}", width="stretch"):
        from proactive import mark_read

        mark_read(key)
        toast_and_rerun("已标记为已读", "📭")


def render_alerts() -> None:
    alerts = get_alerts()
    if not alerts:
        return

    urgent = sum(alert.get("severity") == "high" for alert in alerts)
    summary = f"主动关怀 · {len(alerts)} 条未读"
    if urgent:
        summary += f" · {urgent} 条紧急"
    with st.container(key="care-summary"), st.expander(summary, icon=":material/notifications:"):
        for offset in range(0, len(alerts), 3):
            row = alerts[offset:offset + 3]
            for index, (column, alert) in enumerate(zip(st.columns(len(row)), row), offset):
                with column:
                    _alert_card_with_action(alert, index)


def generate_welcome() -> str:
    data = load_user_data()
    alerts = get_alerts(data=data)
    context = build_context_summary(data=data, alerts=alerts)

    lines = [
        "欢迎回来，我是 **UniLife**，你的校园生活助手。\n",
        "今天先看这几件事。\n",
        "- **课程** · " + context["schedule_summary"].split("\n")[0],
        "- **财务** · " + context["finance_summary"].split("\n")[0],
        "- **待办** · " + context["todo_summary"].split("\n")[0],
        "- **健康** · " + context["health_summary"].split("。")[0] + "。",
    ]

    if alerts:
        lines.append(
            f"\n需要关注：当前有 {len(alerts)} 条提醒，"
            f"最重要的是 {alerts[0]['icon']} {alerts[0]['title']}。"
        )

    lines.append("\n你可以直接说：今天有什么课、帮我记一笔奶茶 18 元、分析这个月花销。")
    return "\n".join(lines)
