from __future__ import annotations

import streamlit as st

from ui.chat import render_chat_tab
from ui.components import apply_pending_toast, render_alerts, render_header
from ui.dashboard import render_dashboard_tab
from ui.finance_view import render_finance_view
from ui.fitness_view import render_fitness_view
from ui.opportunities import render_opportunities
from ui.sidebar import render_sidebar


def render_workspace_tabs() -> None:
    tab_chat, tab_dashboard, tab_finance, tab_fitness, tab_opportunities = st.tabs(
        ["AI 对话", "数据看板", "财务账本", "运动训练", "机会日历"],
    )
    with tab_chat:
        render_chat_tab()
    with tab_dashboard:
        render_dashboard_tab()
    with tab_finance:
        render_finance_view()
    with tab_fitness:
        render_fitness_view()
    with tab_opportunities:
        render_opportunities()


def render_app_layout() -> None:
    apply_pending_toast()
    render_sidebar()
    render_header()
    render_alerts()
    render_workspace_tabs()
