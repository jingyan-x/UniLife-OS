"""Browse verified sources, review notice drafts, and export personal reminders."""
from datetime import datetime, timedelta
import os

import streamlit as st

from agent.opportunity_tools import draft_reminders, recheck_public_reminder, review_reminder, should_recheck
from modules.opportunities import (
    CATEGORIES, OPPORTUNITIES, TOPICS, apply_reminder_review, days_until, export_calendar, reminder,
    remove_reminder, save_reminders, save_topics, saved_reminders, saved_topics, time_label, update_reminder,
)
from modules.public_requirements import search_public
from modules.schedule_import import CAMPUS_TZ
from modules.submission_documents import MAX_REQUIREMENT_CHARS, MAX_REQUIREMENT_MB, extract_requirements
from modules.vision import transcribe_requirement_image
from ui.model_settings import active_chat_settings, active_vision_settings


def render_opportunities() -> None:
    st.subheader("机会日历")
    now = datetime.now(CAMPUS_TZ)
    saved = saved_reminders()
    dated = sum(item["when"] is not None for item in saved)
    waiting = len(saved) - dated
    calendar_label = f"我的日历 · {dated}" + (f" · {waiting} 待公布" if waiting else "")
    discover, inbox, calendar = st.tabs(["发现机会", "导入通知", calendar_label])
    with discover:
        interests = st.multiselect("关注方向", TOPICS, default=saved_topics(), key="opportunity-topics",
                                   on_change=lambda: save_topics(st.session_state["opportunity-topics"]))
        _render_catalog(interests, now, {item["uid"] for item in saved})
    with inbox:
        _render_inbox(interests, saved)
    with calendar:
        _render_calendar()


@st.fragment(run_every="15min")
def _render_calendar() -> None:
    now = datetime.now(CAMPUS_TZ)
    settings = active_chat_settings()
    can_check = bool(settings.api_key and os.getenv("TAVILY_API_KEY", "").strip())
    saved = saved_reminders()
    if can_check:
        due = next((item for item in saved if should_recheck(item, now)), None)
        if due:
            if recheck_public_reminder(due, settings):
                st.rerun()
            saved = saved_reminders()
    if not saved:
        st.info("选一个机会加入日历，或从企业微信通知里提取日期。")
        return
    dated = [item for item in saved if item["when"] is not None]
    if dated:
        st.download_button("导出日历提醒", export_calendar(dated), "unilife-opportunities.ics", "text/calendar")
        st.caption("导出文件含提前一天的提醒。之后有变更时，请在外部日历里同步调整。")
    if waiting := len(saved) - len(dated):
        st.caption(f"{waiting} 项等待日期。确认日期后可导出到日历。")
    st.caption("配置对话模型和 Tavily 后，可复查原文及同官网公告。应用打开时，每个已关注事项约每 6 小时复查一次。")
    for item in saved:
        uid = item["uid"]
        with st.container(border=True):
            st.text(item["title"])
            remaining = days_until(item, now)
            expired = " · 已过期" if remaining is not None and remaining < 0 else ""
            st.caption(f"{item['category']} · {time_label(item)}{expired}")
            if item["source"]:
                st.link_button("打开原文", item["source"], key=f"saved-source-{uid}")
                watch_key = f"watch-{uid}-{item.get('sequence', 0)}"
                st.checkbox("跟踪官网公告", value=item.get("watch", False),
                            disabled=not can_check and not item.get("watch", False),
                            help="开启后会通过 Tavily 查询此公开网址及事项名称。",
                            key=watch_key, on_change=lambda row=item, key=watch_key:
                            update_reminder(row, watch=st.session_state[key]))
                if note := item.get("check_note"):
                    st.text(note)
                    st.caption(f"上次检查 {time_label({'when': item['checked_at']})}")
                if st.button("立即复查官网", key=f"review-source-{uid}", disabled=not can_check or bool(item.get("review")),
                             help="通过 Tavily 复查此公开网址，并按事项名称查询同官网的更新。"):
                    with st.spinner("正在核对公开原文…"):
                        recheck_public_reminder(item, settings)
                    st.rerun()
            if review := item.get("review"):
                _render_review(item, review, "public")
                kept = "继续关注公告。" if item["when"] is None else "已保留原日历安排。"
                if st.button("暂不采用", key=f"dismiss-{uid}", on_click=update_reminder,
                             args=(item,), kwargs={"review": None, "check_note": kept}):
                    st.rerun()
            if st.button("移除", key=f"remove-{uid}", on_click=remove_reminder, args=(uid,)):
                st.rerun()


def _render_review(item: dict, review: dict, context: str) -> None:
    uid = item["uid"]
    cancelled = review["status"] == "cancelled"
    if cancelled:
        st.warning("原文宣布取消" if item["when"] is None else f"原时间 {time_label(item)} · 原文宣布取消")
        action = "确认移除关注" if item["when"] is None else "确认移除提醒"
    elif item["when"] is None:
        st.info(f"公布日期 · {time_label(review)}")
        action = "确认加入日历"
    else:
        st.warning(f"原时间 {time_label(item)} → 新时间 {time_label(review)}")
        action = "确认更新时间"
    st.text(review["evidence"])
    if review["source"]:
        st.link_button("核对变更原文", review["source"], key=f"review-link-{context}-{uid}")
    if st.button(action, key=f"apply-{context}-{uid}", type="primary"):
        try:
            apply_reminder_review(item, review)
        except ValueError as exc:
            st.warning(str(exc))
        else:
            st.session_state.pop("opportunity-review-draft", None)
            st.rerun()


def _render_catalog(interests, now, saved_ids) -> None:
    category = st.segmented_control("机会分类", ("全部", *CATEGORIES[:-1]), default="全部")
    if category == "赛事":
        st.caption("是否纳入综测、评奖或推免，以本校当届认定为准。")
        st.link_button("高校竞赛目录（参考）", "https://statics.scnu.edu.cn/pics/jky/2025/0103/1735910279203826.pdf")
    topics = set(interests)
    entries = [entry for entry in OPPORTUNITIES
               if category in (None, "全部", entry.category) and (not topics or topics.intersection(entry.topics))]
    if not entries:
        st.info("暂无同时符合所选方向和分类的条目。可到「导入通知」查询其他方向的公开征集。")
    for entry in entries:
        with st.container(border=True):
            item = (reminder(entry.title, entry.category, entry.when, entry.source)
                    if entry.when is not None or entry.followable else None)
            st.text(entry.title)
            st.caption(f"{entry.category} · {time_label(item)}" if item else entry.category)
            st.write(entry.detail)
            source, action = st.columns(2)
            source.link_button("打开官方来源", entry.source, key=f"catalog-source-{entry.title}")
            if not item:
                with action.popover("填入已确认日期", key=f"catalog-date-{entry.title}"):
                    _render_manual(now, defaults=(entry.title, entry.category, entry.source))
            elif (remaining := days_until(item, now)) is not None and remaining < 0:
                action.caption("此节点已过期")
            else:
                added = item["uid"] in saved_ids
                label = ("已关注" if added else "先关注公告") if remaining is None else ("已加入" if added else "加入日历")
                action.button(label, key=f"follow-{item['uid']}", disabled=added,
                              on_click=save_reminders, args=([item],))


def _render_inbox(interests, saved) -> None:
    st.caption("可粘贴企业微信通知，或上传截图、PDF。请先遮盖旁人的姓名、学号等信息。")
    settings = active_chat_settings()
    search_enabled = bool(os.getenv("TAVILY_API_KEY", "").strip())
    with st.form("opportunity-notice"):
        by_id = {item["uid"]: item for item in saved}
        selected = st.selectbox("用途", [None, *by_id], format_func=lambda uid:
                                f"核对 · {by_id[uid]['title']} · {time_label(by_id[uid])}" if uid else "添加新提醒")
        pasted = st.text_area("通知原文", max_chars=MAX_REQUIREMENT_CHARS)
        upload = st.file_uploader("截图或 PDF", type=["png", "jpg", "jpeg", "webp", "pdf"],
                                  max_upload_size=MAX_REQUIREMENT_MB)
        public_topic = st.text_input("要搜索的公开赛事、考试或研究主题", max_chars=180, disabled=not search_enabled,
                                     help="此字段会发送给公开搜索服务，群通知不会作为搜索词。")
        vision = active_vision_settings()
        allow_vision = st.checkbox("允许视觉模型识别截图或扫描页", disabled=not vision.api_key)
        st.caption("提取日期会把所选通知文字发给当前对话模型。公开搜索需配置 Tavily。")
        submitted = st.form_submit_button("核对通知并生成草稿", disabled=not settings.api_key, type="primary")
    if not settings.api_key:
        st.caption("配置对话模型后可生成草稿。下面也可以手动添加提醒。")
    if submitted:
        st.session_state.pop("opportunity-drafts", None)
        st.session_state.pop("opportunity-review-draft", None)
        try:
            sources = []
            if pasted.strip():
                sources.append({"label": "粘贴的通知", "text": pasted.strip()})
            if upload is not None:
                reader = (lambda blob: transcribe_requirement_image(blob, vision)) if allow_vision else None
                extracted = extract_requirements(upload.name, upload.getvalue(), reader)
                sources.append({"label": "上传的通知", "text": extracted.text})
                for notice in extracted.notices:
                    st.warning(notice)
            if public_topic.strip():
                try:
                    sources.extend(search_public(public_topic.strip(), suffix=" 官方 报名 通知 截止"))
                except ValueError as exc:
                    st.warning(str(exc))
            if not sources:
                raise ValueError("请输入通知，或搜索一个公开主题。")
            with st.spinner("正在核对来源和日期…"):
                if previous := by_id.get(selected):
                    answer, review = review_reminder(previous, sources, settings)
                    st.session_state["opportunity-review-draft"] = (previous, answer, review)
                else:
                    st.session_state["opportunity-drafts"] = draft_reminders(sources, interests, settings)
        except ValueError as exc:
            st.warning(str(exc))
    if result := st.session_state.get("opportunity-review-draft"):
        previous, answer, review = result
        st.text(answer)
        if review.get("status") in ("changed", "cancelled"):
            current = by_id.get(previous["uid"])
            if current is None or (current["when"], current["source"]) != (previous["when"], previous["source"]):
                st.warning("日历提醒已经变化，请重新复查。")
            else:
                _render_review(current, review, "import")
    if result := st.session_state.get("opportunity-drafts"):
        answer, drafts = result
        st.text(answer)
        chosen = []
        for item in drafts:
            if st.checkbox(f"{item['title']} · {time_label(item)}", key=f"draft-{item['uid']}"):
                chosen.append(item)
            st.caption(item["label"])
            st.text(item["evidence"])
            if item["source"]:
                st.link_button("核对原文", item["source"], key=f"draft-source-{item['uid']}")
        if drafts and st.button("确认加入所选提醒", disabled=not chosen, type="primary"):
            save_reminders(chosen)
            st.session_state.pop("opportunity-drafts", None)
            st.rerun()
    with st.expander("手动添加提醒或关注公告"):
        _render_manual(datetime.now(CAMPUS_TZ))


def _render_manual(now, defaults=None) -> None:
    with st.form(f"opportunity-manual-{defaults[0] if defaults else 'blank'}"):
        title = st.text_input("事项名称", value=defaults[0] if defaults else "", max_chars=160,
                              help="关注未公布事项时，请写清届次和要等的节点，例如 2027 年全国大学生数学建模竞赛队伍报名截止。")
        kind = defaults[1] if defaults else st.selectbox("分类", CATEGORIES, index=len(CATEGORIES) - 1)
        source = defaults[2] if defaults else st.text_input("原文链接", max_chars=1000, help="关注公告需要提供官方网页。")
        day, clock = st.columns(2)
        event_date = day.date_input("日期", value=None, min_value=now.date(), max_value=now.date() + timedelta(days=1826))
        event_time = clock.time_input("时间（北京时间，选填）", value=None, step=60)
        save = st.form_submit_button("保存到日历")
        follow = defaults is None and st.form_submit_button("先关注公告")
        if save or follow:
            try:
                if follow:
                    item = reminder(title, kind, None, source)
                else:
                    if event_date is None:
                        raise ValueError("请选择日期。")
                    start = datetime.combine(event_date, event_time, CAMPUS_TZ) if event_time is not None else event_date
                    item = reminder(title, kind, start.isoformat(), source)
                if (remaining := days_until(item, now)) is not None and remaining < 0:
                    raise ValueError("请选择尚未到期的时间。")
                save_reminders([item])
            except ValueError as exc:
                st.warning(str(exc))
            else:
                st.rerun()
