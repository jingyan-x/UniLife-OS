"""Turn evidence-backed opportunity requirements into a local feasibility preview."""
from agent.task_runtime import tool_schema
from modules.opportunity_plan import due_time, preview_plan

_TEXT = {"type": "string"}
_STEP = {"type": "object", "properties": {
    "title": _TEXT, "due": _TEXT, "evidence": _TEXT, "source": {"type": "integer"},
}, "required": ["title", "due", "evidence", "source"]}
_BUSY = {"type": "object", "properties": {"title": _TEXT, "start": _TEXT, "end": _TEXT},
         "required": ["title", "start", "end"]}
OPPORTUNITY_PLAN_TOOLS = [tool_schema(
    "draft_opportunity_plan",
    "试算未来七天内的一件机会。steps 为最多 3 条已明确的日期节点，due 用北京时间 YYYY-MM-DD HH:MM 或 YYYY-MM-DD。"
    "evidence 逐字摘录日期依据，source 取公开来源编号，或用 0 表示用户提供的原文。关联的最终截止由系统加入。"
    "busy 仅列用户明确提供的额外固定占用，时刻用北京时间 YYYY-MM-DD HH:MM。",
    {"title": _TEXT, "steps": {"type": "array", "items": _STEP}, "busy": {"type": "array", "items": _BUSY}},
    ("title", "steps", "busy"),
)]


def opportunity_plan_action(args, task, now, stage, prompt, profile, data):
    title = " ".join(args["title"].split())
    minutes, linked = profile.get("minutes"), profile.get("linked", "")
    if not 1 <= len(title) <= 120 or type(minutes) is not int or not 15 <= minutes <= 360:
        raise ValueError("请输入有效的事项名称，并在页面填写 15–360 分钟的连续准备时长。")
    if len(args["steps"]) > 3 or len(args["busy"]) > 7:
        raise ValueError("一次可试算至多 3 条公告节点和 7 段个人占用。")
    user_texts = [prompt, *(row["content"] for row in task["dialogue"] if row["role"] == "user")]
    sources = task.get("public_sources", [])
    steps = []
    for row in args["steps"]:
        if set(row) != {"title", "due", "evidence", "source"}:
            raise ValueError("每条公告节点须提供 title、due、evidence 和 source。")
        index, quote, label = row["source"], row["evidence"].strip(), " ".join(row["title"].split())
        if not 0 <= index <= len(sources):
            raise ValueError("source 须为现有公开原文编号，或使用 0 引用用户原文。")
        source = sources[index - 1] if index else None
        bodies = [source["text"]] if source else user_texts
        if not 1 <= len(label) <= 120 or not 3 <= len(quote) <= 300 or not any(quote in body for body in bodies):
            raise ValueError("节点需要有效名称，evidence 须逐字出现在所选原文中，长度为 3–300 字。")
        due = due_time(row["due"])
        steps.append({"title": label, "due": str(due.date()) if len(row["due"]) == 10 else row["due"],
                      "evidence": quote, "source": source["url"] if source else ""})
    busy = []
    for row in args["busy"]:
        if set(row) != {"title", "start", "end"} or not 1 <= len(row["title"].strip()) <= 120:
            raise ValueError("个人占用须包含 title、start 和 end，且 title 为 1–120 字。")
        busy.append(row)
    spec = {"title": title, "minutes": minutes, "steps": steps, "linked": linked, "busy": busy}
    result = preview_plan(data, spec, now, saved=task.get("saved"))
    task["result"] = result
    if not result["start"]:
        task.pop("pending", None)
        return {"status": "no_slot", "first_due": result["first_due"], "longest": result["longest"],
                "unknown_days": result["unknown_days"]}
    return stage("opportunity", result)
