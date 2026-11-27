"""One conversation and confirmation surface for the campus planning tasks."""
from datetime import datetime, timedelta, timezone
import os

from icalendar import Calendar, Event
import streamlit as st

from agent.campus_task_tools import group_status
from agent.planning_tasks import (
    BUDGET, COURSE, FITNESS, GROUP, clear_planning_task, confirm_planning_task,
    load_planning_task, record_group_replies, run_planning_task,
)
from modules.course_changes import campus_time
from modules.fitness_plan import ACTIVITY_LEVELS, adult_estimates
from ui.model_settings import active_chat_settings

_PROMPTS = {
    GROUP: "例如：周五前找 45 分钟，我们四个人要讨论实验报告",
    COURSE: "粘贴调课通知，或问：在光明主校区办完事还来得及上课吗？",
    BUDGET: "例如：现在可用 500 元，帮我算到月底还能花多少",
    FITNESS: "例如：下周有三次空档，想开始力量训练，给我排训练和三餐",
}
_ACTIONS = {"invitation": "确认生成邀约", "meeting": "确认会面时间", "course": "确认更新这一次课",
            "budget": "确认更新月预算", "fitness": "确认保存训练与三餐"}
_FITNESS_WIDGETS = ("plan-eligible", "plan-age", "plan-height", "plan-weight", "plan-sex", "plan-waist",
                    "plan-fat", "plan-activity", "plan-target")


def render_planning_task(mode: str) -> None:
    task = load_planning_task(mode)
    profile = _fitness_profile() if mode == FITNESS else {}
    public_topic = ""
    if mode in (COURSE, FITNESS) and os.getenv("TAVILY_API_KEY", "").strip():
        public_topic = st.text_input("允许搜索的公开主题（选填）", max_chars=180, key=f"public-topic-{mode}",
                                     help="只填写公开关键词。这是发给搜索服务的唯一用户输入。")
    if task.get("public_sources"):
        with st.expander("公开资料"):
            for source in task["public_sources"]:
                st.link_button(source["label"], source["url"])
    if mode == GROUP and task.get("invitation"):
        _render_invitation(task)
    for entry in task.get("dialogue", ()):
        with st.chat_message(entry["role"]):
            st.text(entry["content"])
    if result := task.get("result"):
        if mode == COURSE:
            _render_arrival(result)
        elif mode == BUDGET:
            _render_cash(result)
    if saved := task.get("saved"):
        _render_action(saved, saved=True)
    if pending := task.get("pending"):
        _render_action(pending, saved=False)
        disabled = (mode == FITNESS and
                    (not profile.get("eligible") or profile.get("target") != pending["data"]["target"]))
        if st.button(_ACTIONS[pending["kind"]], type="primary", disabled=disabled, key=f"apply-{mode}"):
            try:
                confirm_planning_task(mode, task, fitness_target=profile.get("target"))
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.rerun()
    settings = active_chat_settings()
    if not settings.api_key:
        st.caption("请先在「模型 API 设置」配置对话模型。")
    prompt = st.chat_input(_PROMPTS[mode], key=f"planning-prompt-{mode}", disabled=not settings.api_key, max_chars=2000)
    if prompt:
        try:
            with st.spinner("正在处理校园任务…"):
                run_planning_task(mode, task, prompt, settings, profile=profile, public_topic=public_topic)
        except ValueError as exc:
            st.error(str(exc))
        else:
            st.rerun()
    if task and st.button("结束此任务", key=f"clear-{mode}"):
        try:
            clear_planning_task(mode, task)
        except ValueError as exc:
            st.error(str(exc))
        else:
            st.rerun()


def _render_invitation(task: dict) -> None:
    status = group_status(task)
    with st.expander("邀约与组员回填", expanded=True):
        st.caption("让组员在「数据看板 → 我们什么时候都空 → 回填时段」粘贴邀约码，再把回填码发给你。")
        st.code(task["invitation"]["code"], language=None)
        st.caption(f"已收到 {status['received']} / {status['required']} 位组员回填。发起人另行确认能否到场。")
        st.dataframe([{"序号": row["slot"], "候选开始": row["start"], "可来": row["yes"],
                       "待定": row["maybe"], "不能来": row["no"], "发起人课表": row["organizer"]}
                      for row in status["slots"]], hide_index=True, width="stretch")
        with st.form("agent-poll-replies", clear_on_submit=True):
            replies = st.text_area("组员回填码（每行一个）", max_chars=32000)
            if st.form_submit_button("录入组员回填"):
                try:
                    invalid = record_group_replies(task, replies.splitlines())
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    st.session_state["agent_poll_invalid"] = invalid
                    st.rerun()
        if invalid := st.session_state.pop("agent_poll_invalid", []):
            st.warning("这些行的回填码无效或来自另一份邀约：" + "、".join(map(str, invalid)))


def _render_arrival(plan: dict) -> None:
    with st.container(border=True):
        st.subheader(plan["status"])
        st.write(f"最晚出发 **{plan['latest_departure']}** · 到达截止 {plan['deadline']}")
        st.text(f"{plan['fastest_arrival']} 至 {plan['conservative_arrival']} · 保守余量 {plan['conservative_slack']} 分钟")
        st.text(f"交通 {plan['walk'][0]}–{plan['walk'][1]} 分钟 · 办事 {plan['activity']} 分钟 · 预留 {plan['buffer']} 分钟")
        st.caption(plan["basis"])
        if plan["source"]:
            st.link_button("校区面积来源", plan["source"])


def _yuan(cents: int) -> str:
    return f"¥{cents / 100:,.2f}"


def _render_cash(report: dict) -> None:
    with st.container(border=True):
        st.subheader("月底现金试算")
        st.text(f"{report['as_of']} · 当前可用 {_yuan(report['balance_cents'])} · 剩余 {report['days']} 天")
        st.text(f"固定支出 {_yuan(report['fixed_cents'])} · 未到账 {_yuan(report['expected_income_cents'])}")
        st.dataframe([{"情景": label, "日均可花": _yuan(value["daily_cents"]),
                       "首次固定支出缺口": value["fixed_cost_shortfall_on"] or "无",
                       "月底付完固定支出后": _yuan(value["month_end_before_flexible_cents"])}
                      for label, value in (("保守", report["baseline"]), ("预计收入到账", report["with_income"]))],
                     hide_index=True, width="stretch")
        st.caption("同日预计收入按当天账单之后入账。试算从你提供的实际余额开始。")


def _fitness_profile() -> dict:
    # Copy the session-only draft back when the task's widgets were unmounted.
    for key, value in st.session_state.get("fitness_profile_draft", {}).items():
        st.session_state.setdefault(key, value)
    with st.expander("本地身体参数与热量目标"):
        eligible = st.checkbox("本人已满 18 岁，无孕期或哺乳期，适合使用一般成人估算", key="plan-eligible")
        first, second, third = st.columns(3)
        age = first.number_input("年龄", 18, 100, value=None, key="plan-age")
        height = second.number_input("身高（cm）", 130.0, 230.0, value=None, key="plan-height")
        weight = third.number_input("体重（kg）", 35.0, 300.0, value=None, key="plan-weight")
        first, second, third = st.columns(3)
        sex = first.selectbox("公式用性别", ("男", "女"), index=None, key="plan-sex")
        waist = second.number_input("腰围（cm，选填）", 45.0, 200.0, value=None, key="plan-waist")
        measured = third.number_input("已测体脂率（%，选填）", 2.0, 65.0, value=None, key="plan-fat")
        first, second = st.columns(2)
        activity = first.selectbox("平时活动", tuple(ACTIVITY_LEVELS), index=None, key="plan-activity")
        target = second.number_input("已确认每日摄入目标（kcal）", 1200, 5000, value=None, key="plan-target")
        profile = {"eligible": eligible, "age": age, "height": height, "weight": weight, "sex": sex, "waist": waist,
                   "measured_fat": measured, "activity": activity, "target": target}
        if estimate := adult_estimates(profile):
            st.text(f"BMI {estimate['BMI']} · 体脂率 {estimate['体脂率'] or '待测'}"
                    + (f" · {estimate['体脂来源']}" if "体脂来源" in estimate else ""))
            if maintain := estimate.get("维持估计_kcal"):
                st.text(f"估计维持摄入 {maintain[0]}–{maintain[1]} kcal/天，按所选活动水平换算。")
                midpoint = sum(maintain) // 2
                if 1200 <= midpoint <= 5000:
                    st.button("用维持估算填入目标", on_click=st.session_state.update,
                              args=({"plan-target": midpoint},))
        st.caption("表单原始身体参数用于本地计算，Agent 可读取估算结果。减脂摄入目标由你确认后填入。")
        st.link_button("静息能量估算来源", "https://pubmed.ncbi.nlm.nih.gov/2305711/")
        st.link_button("围度体脂估算来源", "https://www.nature.com/articles/s41598-018-29362-1")
    st.session_state["fitness_profile_draft"] = {key: st.session_state[key] for key in _FITNESS_WIDGETS}
    return profile


def render_fitness_plan(plan: dict) -> None:
    st.dataframe([{"开始": row["start"], "运动": row["sport"], "分钟": row["minutes"], "课表": row["calendar"]}
                  for row in plan["training"]], hide_index=True, width="stretch")
    cols = st.columns(3)
    for column, row in zip(cols, plan["meals"]):
        column.metric(row["meal"], f"{row['kcal']} kcal")
    st.caption(f"每日摄入目标 {plan['target']} kcal。计划与实际记录分开保存。")


def _render_action(action: dict, *, saved: bool) -> None:
    data = action["data"]
    kind = action["kind"]
    if kind == "invitation" and saved:
        return
    with st.container(border=True):
        st.subheader("已确认" if saved else "等待确认")
        if kind == "invitation":
            st.text(f"{data['title']} · {data['minutes']} 分钟 · 待 {data['invitees']} 位组员回填")
            st.text("\n".join(data["slots"]))
        elif kind == "meeting":
            st.text(f"{data['title']} · {data['start']} · {data['minutes']} 分钟")
            st.caption("确认即表示发起人也能参加此时段。")
            if saved:
                st.download_button("下载会面日历", _calendar_event(action), "unilife-meeting.ics", "text/calendar")
        elif kind == "course":
            old, new = data["move"]["old"], data["move"]["new"]
            st.text(f"{old['course']} · {old['date']} {old['time']} {old['location']}")
            st.text(f"改为 {new['date']} {new['time']} {new['location']}")
            st.caption(f"通知组别 · {data['group']}" if data["group"] else "请对照通知原文确认适用范围。")
            st.text(data["evidence"])
            if data["move"]["conflict"]:
                display = st.warning if data["move"]["overlap"] else st.caption
                display(data["move"]["conflict"])
        elif kind == "budget":
            st.text(f"{data['month']} 月预算 · {_yuan(data['previous_budget_cents'])} → {_yuan(data['budget_cents'])}")
            st.caption("含预计收入的情景" if data["include_expected"] else "保守情景")
        elif kind == "fitness":
            render_fitness_plan(data)


def _calendar_event(action: dict) -> bytes:
    data = action["data"]
    start = campus_time(data["start"])
    calendar = Calendar()
    calendar.add("prodid", "-//UniLife OS//Meeting//CN")
    calendar.add("version", "2.0")
    event = Event()
    event.add("uid", f"{action['token']}@unilife")
    event.add("dtstamp", datetime.now(timezone.utc))
    event.add("summary", data["title"])
    event.add("dtstart", start.astimezone(timezone.utc))
    event.add("dtend", (start + timedelta(minutes=data["minutes"])).astimezone(timezone.utc))
    calendar.add_component(event)
    return calendar.to_ical()
