# Agent and scheduling design in UniLife OS

[简体中文](agent-design.zh-CN.md) · [Back to the project](../README.en.md)

“Can I fit this in?” depends on two times. The first is the earliest deadline that still needs action. The second is a gap long enough to prepare. UniLife gets the first from a notice and the second from local records. The user can review both before approving the plan. [Agent tool](../agent/opportunity_plan_tools.py) · [Local planner](../modules/opportunity_plan.py)

## Read the notice, preview the plan, then confirm it

| Step | What the app records or checks |
| --- | --- |
| Find the evidence | The agent distinguishes the department deadline from the organizer’s deadline and quotes the relevant wording. Public search uses the topic the user supplies. The agent can ask for missing details. |
| Preview | Given a preparation duration, a timetable, and other commitments, Python finds available intervals. Existing deadlines appear alongside the plan so the user can check work that still needs time. |
| Confirm | The app rechecks times and deadlines, then saves the preparation block, deadline to-dos, and receipt in one write transaction. Retrying the same confirmation returns the original receipt. |
| Recheck a change | Once a linked date change is confirmed, the same inputs are used to recalculate the plan. The app preserves the preparation block if it still fits. Confirming the revision reuses the to-do IDs. |

Conversation history and task state have separate records. A turn allows up to five rounds of tool use and 16 calls, with tool arguments checked at dispatch. The UI and local service enforce confirmation before saving. One local data read supplies the finance, training, class, and alert views used to build a context summary. Profiling the same entry point on isolated sample data before and after the refactor counted 23 calls to `load_user_data()` before and one after. These are read counts. End-to-end latency also depends on the model and search provider. [Tool loop](../agent/harness.py) · [Task confirmation](../agent/planning_tasks.py) · [Context summary](../modules/context_builder.py)

## Finding one preparation block

1. Use daily windows from 08:00 to 22:00 for seven days, starting today. Turn classes, confirmed meetings, workouts, preparation blocks, and any extra times provided by the user into occupied intervals. A day with a class whose clock time is unknown is held out of automatic planning.
2. Clip the work windows at the earliest incomplete deadline and pad existing commitments by ten minutes on each side. For a notice that gives a date without a time, plan to finish on the previous day. A regular to-do deadline is a point in time. Its work still needs a duration.
3. Sort by start time and sweep forward, merging overlaps by keeping the later end. Keep a busy interval in the sweep if it stretches into the next day’s work window. Retain an existing preparation block when it fits. Otherwise, choose the first gap long enough.

For one uninterrupted block, inspecting the available gaps is enough to decide feasibility. Sorting takes `O(n log n)` and the sweep takes `O(n + d)`, where `n` is the number of occupied intervals and `d` is the number of daily windows, capped at seven. A seeded test compares the sweep with an independent minute-by-minute implementation on 300 calendars, covering overlapping and overnight blocks, excluded days, and buffers. [Implementation](../modules/opportunity_plan.py) · [Oracle test](../tests/test_opportunity_plan.py)

## Three ideas worth carrying forward

- **Take the checkpoint idea from LangGraph.** LangGraph saves state between nodes and can resume an interrupted workflow. UniLife already stores plans and confirmations locally. Use concrete workflows such as multi-user replies, crash recovery, or external writes to decide when a durable graph earns its place. External writes still need their own operation IDs and receipts. [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence) · [Anthropic Managed Agents](https://www.anthropic.com/research/managed-agents)
- **Use AgentRx’s approach to locating a failure.** A wrong result may start with a missed source, an incorrectly interpreted step, or a change between preview and confirmation. Check what each of those stages produced, then use actual to-do IDs to verify the write. When swapping models, track completion, model calls, and the resulting local state. [AgentRx paper](https://aclanthology.org/2026.findings-emnlp.598/) · [Harness-Bench verification protocol](https://arxiv.org/html/2605.27922v2)
- **Consider CP-SAT when tasks start competing for resources.** Several preparation blocks with ordering, equipment, and advisor constraints make a concrete constraint-programming problem. Use interval variables, precedence, and exclusivity in OR-Tools, then compare solve time, feasibility, and the number of changes on real timetables. [OR-Tools scheduling example](https://developers.google.com/optimization/scheduling/job_shop)

## Find your way around the code

Start with [`app.py`](../app.py). The UI is in `ui/`, the agent and tools are in `agent/`, and the local calculations are in `modules/`. Run `python -m pytest` for the full suite. To check scheduling and the Opportunity Calendar, run `python -m pytest tests/test_opportunity_plan.py tests/test_planning_tasks.py tests/test_opportunities.py`.

See the [interface design notes](设计系统.md), [harness research](harness-research.md), and [task design](校园Agent任务编排设计.md) for more detail in Chinese.
