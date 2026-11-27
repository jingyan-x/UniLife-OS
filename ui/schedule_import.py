"""Preview and commit an import from the dashboard."""
from datetime import timedelta

import pandas as pd
import streamlit as st

from modules.persistence import import_courses
from modules.schedule import campus_today, schedule_source
from modules.schedule_import import SUAT_PORTAL, SUAT_TIMETABLE, parse_timetable
from modules.suat_sync import SuatSync, SuatSyncError
from ui.components import toast_and_rerun

_TEMPLATE = "课程名称,星期,上课时间,教室,教师,类型,周次,日期\n线性代数,周一,08:30-10:00,教学楼 A201,张老师,必修,,\n"
_COLUMNS = {"weekday": "星期", "time": "时间", "course": "课程", "location": "地点",
            "teacher": "教师", "type": "类型", "weeks": "教学周", "date": "具体日期"}


def render_schedule_import() -> None:
    source = schedule_source()
    if source:
        st.caption(f"最近导入 · {source}")

    with st.expander("导入个人课表"):
        method = st.radio("导入来源", ["课表文件", "深圳理工大学教务"], horizontal=True)
        from_school = method == "深圳理工大学教务"
        synced = None
        if from_school:
            _render_school_sync()
            synced = st.session_state.get("suat_synced_csv")
            if synced:
                st.info("已读取教务课表。有周次的课程须填写教学第 1 周的周一，填好后自动导入。")
                if st.button("放弃本次同步"):
                    st.session_state.pop("suat_synced_csv", None)
                    st.rerun()
            with st.popover("手动导入帮助"):
                st.link_button("学校教务首页", SUAT_PORTAL)
                st.link_button("打开个人课表", SUAT_TIMETABLE)
                st.markdown(
                    "可上传教务表格或日历，也可复制课程明细表。"
                    "如果学校页面没有导出功能，可在 Chrome 或 Edge 加载项目的 `integrations/suat` 扩展。"
                )
        else:
            st.download_button("下载 CSV 模板", "\ufeff" + _TEMPLATE,
                               file_name="unilife-timetable.csv", mime="text/csv")
        upload_id = st.session_state.get("_schedule_upload_id", 0)
        file = st.file_uploader("选择课表文件", type=["csv", "tsv", "xlsx", "xls", "ics"],
                                key=f"schedule_file_{upload_id}")
        pasted = st.text_area("粘贴课程明细表（含表头）", key=f"schedule_paste_{upload_id}") if from_school else ""
        today = campus_today()
        is_calendar = not synced and file is not None and file.name.lower().endswith(".ics")
        if is_calendar:
            calendar_from = st.date_input("日历导入起始日", value=today - timedelta(days=today.weekday()),
                                          help="导入从起始日起 26 周内的课程。")
            term_start = None
        else:
            calendar_from = None
            term_start = st.date_input("教学第 1 周的周一（有周次时填写）", value=None,
                                       help="例如 1-16 周、1-16(单周)。只有固定上课日期的文件可留空。")
        if not synced and file is None and not pasted.strip():
            return
        if not synced and file is not None and pasted.strip():
            st.info("已选择课表文件，将预览此文件。")
        if synced:
            name, payload = "suat-timetable.csv", synced
        elif file is not None:
            name, payload = file.name, file.getvalue()
        else:
            name, payload = "school-table.tsv", pasted.encode("utf-8")
        try:
            courses = parse_timetable(name, payload, term_start=term_start, calendar_from=calendar_from)
        except ValueError as exc:
            st.warning(str(exc))
            return

        if synced:
            _save_schedule(courses, from_school=True, automatic=True)
            return

        st.caption(f"预览 · 共 {len(courses)} 条课程记录")
        preview = pd.DataFrame(courses).rename(columns=_COLUMNS)
        st.dataframe(preview, hide_index=True, width="stretch", height=230)
        replace = st.checkbox("用本次文件替换之前的导入课表", help="手动添加的课程会保留。")
        if st.button("确认导入课表", type="primary"):
            _save_schedule(courses, from_school=from_school, replace=replace)


def _save_schedule(courses: list[dict], *, from_school: bool, replace: bool = False,
                   automatic: bool = False) -> None:
    source = "深圳理工大学教务" if from_school else "本地课表文件"
    try:
        added = import_courses(courses, source=source, replace=replace)
    except OSError:
        st.error("课表保存失败，请检查本地数据目录的写入权限。")
        return
    if automatic:
        st.session_state.pop("suat_synced_csv", None)
        st.session_state["suat_sync_message"] = f"教务课表已同步，共读取 {len(courses)} 条，新增 {added} 条。"
    st.session_state["_schedule_upload_id"] = st.session_state.get("_schedule_upload_id", 0) + 1
    toast_and_rerun(f"课表已保存，新增 {added} 条课程记录。", "📅")


def _render_school_sync() -> None:
    st.caption("默认使用系统浏览器已有的教务登录。在个人课表页点「同步到 UniLife」后自动合并。")
    job = st.session_state.get("suat_sync_job")
    if job is not None:
        _watch_school_sync(job)
        return
    if message := st.session_state.get("suat_sync_message"):
        st.success(message)
    if error := st.session_state.get("suat_sync_error"):
        st.warning(error)
    local = st.get_option("server.address") in {"127.0.0.1", "localhost", "::1"}
    if not local:
        st.info("自动同步需在运行 UniLife OS 的本机操作。也可上传课表文件。")
    else:
        st.caption("首次使用请在默认的 Edge 或 Chrome 加载或刷新 `integrations/suat` 扩展。")
    disabled = not local or bool(st.session_state.get("suat_synced_csv"))
    main, fallback = st.columns(2)
    default = main.button("用默认浏览器同步课表", type="primary", disabled=disabled)
    isolated = fallback.button("独立窗口同步", disabled=disabled)
    if default or isolated:
        for key in ("suat_sync_message", "suat_sync_error"):
            st.session_state.pop(key, None)
        st.session_state["suat_sync_job"] = SuatSync(use_default_browser=default)
        st.rerun()


@st.fragment(run_every=1)
def _watch_school_sync(job: SuatSync) -> None:
    if job.result.done():
        st.session_state.pop("suat_sync_job", None)
        try:
            payload = job.result.result()
        except SuatSyncError as exc:
            st.session_state["suat_sync_error"] = str(exc)
        else:
            if not job.cancelled.is_set():
                st.session_state["suat_synced_csv"] = payload
        st.rerun()
    if job.use_default_browser:
        if job.course_page_open.is_set():
            st.info("请在默认浏览器的教务课表页点击「同步到 UniLife」。")
        else:
            st.info("等待默认浏览器连接课表扩展。登录到期时，请在学校页面重新登录。")
    elif job.course_page_open.is_set():
        st.info("正在读取个人课表。若页面是周历，请在学校窗口切换到列表或学期网格视图。")
    else:
        st.info("请在打开的学校窗口完成登录，进入个人课表。")
    if st.button("取消本次同步", disabled=job.cancelled.is_set()):
        job.cancelled.set()
