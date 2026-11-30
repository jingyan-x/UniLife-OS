# UniLife OS 的 Agent 与排程设计

[English](agent-design.en.md) · [返回项目介绍](../README.md)

学生问「来得及报名吗」时，系统需要找出两个时间。一个是仍需办理的最早截止，另一个是课表里足够长的空档。前者来自公告，后者来自本地记录。两边都能核对，给出的安排才值得确认。 [任务入口](../agent/opportunity_plan_tools.py) · [本地试算](../modules/opportunity_plan.py)

## 读公告、试算和确认

| 步骤 | 应用记录或检查什么 |
| --- | --- |
| 找依据 | Agent 区分学院收件和主办方截止，引用相应原文。公开搜索使用用户指定的主题。数据不足时可以追问。 |
| 试算 | 给定准备时长、课表和其他占用，Python 计算空档。已记录的截止单独展示，方便用户核对还没留出时间的工作。 |
| 确认 | 重新核对截止和时段，在同一写入事务里保存准备块、截止待办和回执。同一确认重试返回原回执。 |
| 改期 | 关联公告已确认改期后，用保存的条件重算。同一块时间够用就保留，确认后的待办沿用原 ID。 |

对话历史和任务状态分别维护。单次对话最多开放 5 轮工具调用和 16 次调用，工具参数经过校验。确认动作由页面和业务逻辑执行。摘要从一次本地数据读取构造，财务、训练、课表和提醒都使用这一份数据。用隔离样例剖析同一个摘要入口时，`load_user_data()` 的调用次数从 23 降到 1。这是读取次数，端到端延迟还取决于模型和搜索服务。 [工具循环](../agent/harness.py) · [任务确认](../agent/planning_tasks.py) · [摘要](../modules/context_builder.py)

## 一个准备块怎么找

1. 取今天起七天，每天使用 08:00–22:00。把课表、已确认的组会、训练、准备块和用户补充的已知安排投影为占用区间。只有节次而缺少时钟的课程会让当天退出自动试算。
2. 用最早的未完成截止裁剪工作时段。每段已有占用两侧各预留 10 分钟。公告只有日期时，计划按前一日完成。一般待办的截止是时间点，需另外确认完成它要留多少时间。
3. 按开始时间排序，从前到后扫描。遇到重叠区间，把右边界取到较晚的结束时间。冲过今日工作窗口的占用保留给下一天。旧准备块仍完整落在空档里就保留，否则取第一个足够长的空档。

对一个不可拆分的准备块，检查全部空档就能判断是否存在解。排序需要 `O(n log n)`，随后扫描需要 `O(n + d)`，`n` 是占用区间数，`d` 是日窗口数，最多七天。回归用独立的逐分钟标记法对照 300 组固定种子的输入，覆盖重叠、跨午夜、日期跳过和缓冲边界。逐分钟方法用于验结果，运行时使用区间扫描。 [算法](../modules/opportunity_plan.py) · [对照测试](../tests/test_opportunity_plan.py)

## 三个值得带进下一轮的做法

- **借 LangGraph 的检查点思想。** LangGraph 在节点之间保存状态，并能中断后恢复。UniLife 的本地任务已能保存计划和确认状态。以后接入跨用户回填、进程重启后继续或外部系统写入，再用实际失败流程比较现有事务与持久化图。外部写入仍应留自己的操作 ID 与回执。 [LangGraph 持久化](https://docs.langchain.com/oss/python/langgraph/persistence) · [Anthropic Managed Agents](https://www.anthropic.com/research/managed-agents)
- **借 AgentRx 的错误定位方法。** 一个坏结果可能是原文没搜到，可能是模型拿错了节点，也可能是确认时数据变了。先在回归中断言这些阶段各自的产物，用真实待办 ID 验证最终写入。换模型时，同时记录成功率、模型调用次数和修改后的本地状态。 [AgentRx 论文](https://aclanthology.org/2026.findings-emnlp.598/) · [Harness-Bench 验证协议](https://arxiv.org/html/2605.27922v2)
- **多个任务再考虑 CP-SAT。** 一旦需要同时决定多个准备块的先后、共享设备和导师时段，就有了明确的约束求解问题。可以拿 OR-Tools 的区间变量、先后关系和互斥约束，用一组真实课表对比求解时间、可行率和改动次数。 [OR-Tools 调度示例](https://developers.google.com/optimization/scheduling/job_shop)

## 看代码与运行测试

从 [`app.py`](../app.py) 开始。页面代码在 `ui/`，Agent 和工具在 `agent/`，本地计算在 `modules/`。运行 `python -m pytest` 可以执行全量测试。只测机会日历和排程时，运行 `python -m pytest tests/test_opportunity_plan.py tests/test_planning_tasks.py tests/test_opportunities.py`。

更多资料见 [界面设计](设计系统.md)、[Harness 调研](harness-research.md) 和 [任务编排](校园Agent任务编排设计.md)。
