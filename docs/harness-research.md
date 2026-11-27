# UniLife OS Agent Harness 调研

从单次工具调用扩展到跨回合校园任务的框架、功能和验收标准，见[校园 Agent 任务编排](校园Agent任务编排设计.md)。

检索截至 2026 年 11 月 27 日（北京时间）。范围包括模型与工具的执行循环、上下文、可观测性、评测和权限。论文结果均来自作者的测试环境，校园助手需要用自己的任务和数据复测。

## 当前代码与建议

基线 `3dec94a` 已经在 `agent/` 中按校园业务拆分工具。执行工具的协议和执行循环分别位于 `agent/executor.py` 与 `modules/chat_engine.py`。循环内固定使用一个进程级客户端，历史按消息条数裁剪，单轮工具数量无限制。参数解析失败会用空对象继续执行。开发视图的最近调用记录在进程内共享，包含原始参数和结果。`modules/context_builder.py` 为系统提示收集多个领域的摘要，包含体重、预算、行程和待办。用户选择第三方模型端点后，这些信息也会发给该端点。

沿用现有校园业务工具和 Streamlit 入口。把连接设置、模型协议转换、轮次与工具数量上限、终止原因放进一次运行所需的后端接口，把工具注册、参数校验和结果转换留在业务工具一侧。第一阶段可以用项目已有的 OpenAI Python SDK，通过小规模校园任务评测再判断是否需要持久执行框架。

### 已有实现

- `agent/harness.py` 以完整对话回合裁剪历史，对工具轮次、次数、参数和返回长度设限。协议适配器沿用 Chat Completions，工具调用追踪只保留工具名和结果。
- `agent/provider.py` 与 Agent 页的模型设置支持同一会话内切换端点、模型和密钥。新的系统提示按问题查询相关数据，原来的全领域状态摘要仅用于本地欢迎展示。
- 回归场景验证工具调用往返和实际记账状态，也检查教务课表的去重、教学周和 ICS 例外日期。校内账号登录后的页面兼容性需要真实会话验证。

## 本轮架构复核与改动

原来的 24,000 字符限制处理的是进入回合前的历史。四轮各返回四条 3,000 字符的工具结果时，仅消息正文就能累积到约 48,000 字符。工具声明、参数和模型推理字段还会增加请求大小。试点先处理这条已复现的增长路径。

### 从开源实现借用的结构

| 实现 | 执行结构与关键机制 | UniLife 采用或评估的条件 |
| --- | --- | --- |
| **Pi** | 工具循环、内部消息类型和供应商传输分层。每次请求先调用 `transformContext`，随后转为模型协议。工具前置钩子和结果事件分别归属执行阶段。 | 已在每次模型请求前生成独立的消息视图，业务工具照常返回值。 [循环源码](https://github.com/agentic-labs/pi-mono/blob/main/packages/agent/src/agent-loop.ts) |
| **Deep Agents** | 用中间件在调用前改变模型输入。摘要有触发阈值和最近消息保留量，较旧历史可转存到独立后端。 | 当前短任务采用确定性压缩。需要多次找回历史才评估转存、摘要和额外调用的成本。 [架构](https://github.com/langchain-ai/deepagents/blob/main/libs/ARCHITECTURE.md) · [摘要实现](https://github.com/langchain-ai/deepagents/blob/main/libs/deepagents/deepagents/middleware/summarization.py) |
| **Codex App Server** | `thread` 表示会话，`turn` 表示一次运行，`item` 表示工具或其他活动。事件可关联开始与终止，调用方能区分完成、中断、失败。 | 后续本地诊断可用运行 ID、模型次数、工具耗时和终止原因。现有聊天记录会保存用户可见的工具结果，需要与诊断元数据有各自的用途和权限。 [协议](https://learn.chatgpt.com/docs/app-server) · [源码](https://github.com/openai/codex/tree/main/codex-rs/app-server) |
| **LangGraph** | 持久检查点、节点写入和中断状态关联到线程。恢复可复用已完成节点的写入，外部业务操作仍需自己的幂等保证。 | 多人审批、跨重启继续或外部系统重试出现时，比较持久图框架与业务操作账本。 [持久化](https://docs.langchain.com/oss/python/langgraph/persistence) · [中断](https://docs.langchain.com/oss/python/langgraph/interrupts) |
| **OpenAI Agents SDK** | 工具支持前后校验和按需批准。追踪用 trace/span 关联模型、工具和运行，敏感载荷有独立控制。 | 提交检查通过页面选择确定流程，由用户核对规则后执行。性能诊断采用本地最少元数据的方案适合当前部署。 [工具校验](https://github.com/openai/openai-agents-python/blob/main/docs/guardrails.md) · [追踪](https://openai.github.io/openai-agents-python/tracing/) |

### 从论文方法到当前算法

1. **逐请求预算已落地。** 在每次调用模型前计算序列化消息长度，阈值为 32,000 字符。先缩短较早的长工具结果，再裁剪旧对话，最后按需缩短当前批次中的部分结果。当前 `assistant` 工具调用和对应的 `tool` 回执始终配对，模型供应商所需的 `reasoning_content` 原样保留。仍然过长时结束本轮，并保留已经执行过的操作结果供查看。该预算适用于消息字段，工具 schema、供应商序列化开销与实际 token 另计。 [Agency §4.2](https://arxiv.org/html/2611.12122v1) · [ACON](https://proceedings.mlr.press/v306/kang26b.html)
2. **固定的提交检查流程已落地。** 页面选择模板或短模型请求，草稿经过类型校验、原文引用核对和人工编辑。确定性检查器接收规则与本次材料，直接返回检查结果，无需为这项工作组装工具图。STITCH 提出的预制原语选择与执行分离，适合用来审视这条边界。 [STITCH §4–5](https://arxiv.org/html/2609.38912v1)
3. **终态回归已加到实际入口。** 测试走现有课表查询生成 16 份工具结果，验证每次模型请求的长度、最新观察、工具调用 ID 和供应商状态。页面端测试实际上传 PDF 和 ZIP，协议测试确认规则提取请求只含规则文字并拒绝没有匹配原文的证据。继续评估时，把完成与否、输出正确性和实际写入状态分开统计。 [Harness-Bench](https://arxiv.org/html/2605.27922v2) · [When Agents Fail](https://arxiv.org/html/2610.32483v1)

Agency 的实验还包括机械去重复、按复用概率回收旧观察和批量工具。ACON 用压缩前后成败不同的轨迹来更新保留准则。CTXAgent 则让模型决定何时摘要或整理上下文，在 35–212 轮的测试中，七个模型里只有两个表现出较一致的分数与成本增益。UniLife 当前选用较小的确定性约束，等有可重放的真实失败再衡量源字段专用压缩、动态摘要或批处理。论文所报的 token 和成本改善来自作者的实验设置。 [Agency](https://arxiv.org/html/2611.12122v1) · [ACON](https://proceedings.mlr.press/v306/kang26b.html) · [CTXAgent §3、§5–6](https://arxiv.org/html/2610.34425v1)

下一项实用改进是区分工具拒绝、执行错误和已写入回执。目前工具入口返回字符串，重复操作缓存会将被包装的失败与成功结果作同样处理。应先用业务终态测出失败场景，再调整返回类型和重复调用语义。

本轮提交检查新增 370 行生产代码，其中本地规则与文件核对 216 行、模型草稿适配 48 行、现有看板内的交互 106 行。看板入口增加 2 行，Harness 增加 43 行请求预算和压缩代码。实现沿用项目现有依赖。复核覆盖规则校验、ZIP 目录读取、模型适配、页面接线、Harness 请求投影及对应测试。

## 论文

### 对当前重构最直接

- **System Optimizations for Cost-Efficient Agent Harnesses**，Jongseok Park 等，2026-11-09，arXiv v1 预印本。Agency 在现有 harness 上实现工具结果压缩、历史清理和减少工具交互轮次等优化。论文的 100 项软件工程任务与 100 项文档检索任务中，联合策略最高降低 35% 成本，平均成本与准确度分别为基线的 77% 和 97%。效果随任务、模型和计费方式改变。校园助手可先裁剪工具输出中的重复文本，保留课程周次、地点、记录 ID 和写入是否成功，再测变化。 [全文 §4–6](https://arxiv.org/html/2611.12122v1)
- **When Agents Fail: Model or Harness—Who’s to Blame?**，Shao Zhang 等，2026-10-23，arXiv v1，作者标注在审。研究对六个基准上的模型与 harness 组合记录了 52,168 条运行轨迹，发现任务得分和有效终止率会支持不同的选择。结论适用于所测任务与模型版本。Agent 页面更换 API 后，评测应同时检查请求能否完成、工具能否按协议往返，以及实际业务状态是否达到预期。 [全文 §4–6](https://arxiv.org/html/2610.32483v1)
- **Harness-Bench: Evaluating Agent Harnesses across Models and Realistic Workflows**，Yilun Yao 等，2026-10-15，arXiv v2 预印本。300 项隔离任务通过任务专用规则验证最终产物，覆盖七个 harness 与十个模型后端。GLM-5.3 在通用任务上的满分率随 harness 变化达 13.5 个百分点。单个任务与配置的组合仅运行一次。UniLife OS 可以用固定课表和待办数据直接断言状态，分别记录任务结果、终止原因和资源消耗。 [v2 全文 §3–4、附录 A](https://arxiv.org/html/2605.27922v2) · [基准源码](https://github.com/Qihoo360/harness-bench)
- **An Empirical Study of Harness Design for Coding Agents**，Run-Ze Fan 等，2026-09-17，arXiv v1 预印本。作者固定执行循环，在四个模型、两个代码任务基准中改变计划、工具和上下文策略。先按规则删去冗长观测，再按需摘要，取得该实验中最好的整体成本表现之一。代码任务和模型范围限制了结论的外推。UniLife OS 宜先按完整回合缩短历史并设置大小预算，后续再根据错误案例考虑引入模型摘要。 [全文 §3、§6](https://arxiv.org/html/2609.20804v1)
- **ACON: Optimizing Context Compression for Long-horizon LLM Agents**，Minki Kang 等，ICML 2026 正式论文。作者对照完整和压缩后的轨迹，用失败案例迭代观测与历史的压缩规则。在 AppWorld、OfficeBench 和多目标问答上，峰值 token 降低 26–54%，任务完成率相对既有压缩方法提升。这里可借鉴其验证方法，对照压缩前后的校园问答案例，检查当前学期、周数和最近完成的修改是否仍可还原。 [会议论文集](https://proceedings.mlr.press/v306/kang26b.html) · [作者实现](https://github.com/microsoft/acon)

### 运行控制与后续方向

- **Composing Task-specific Agent Harnesses at Test Time with Reusable Primitives**，Peng Kuang 等，2026-09-30，arXiv v1 预印本。STITCH 从预先实现的模块中选取适用能力，由确定性编译器组装。在论文的编码与终端任务中，相比固定基线的成功率最高增加约 12 个百分点。可借鉴预定义模块与执行契约，在课表预览、导入提交和对话查询中复用同一规范化数据接口。 [全文 §4–5](https://arxiv.org/html/2609.38912v1) · [作者实验室解读](https://dream.ischool.illinois.edu/blogs/same_harness_for_every_task.html)
- **Harness Matters: Measuring and Dissecting Security Resilience in Web Agents**，Xinyi Wu 等，2026-11-09，arXiv v1。论文附录收录 2027 IEEE S&P 项目委员会的录用评议，检索时会议的公开录用页尚未列出条目。研究以受控网页环境中的配对可用性任务评估安全行为，观察到模型和 harness 均显著影响结果。实验范围是网页代理。对校园助手最直接的启发是由应用自身控制工具分派，把导入内容视为数据，并将账号登录与课表提取限定在用户主动发起的教务流程中。 [全文 §IV、§VI、附录 E](https://arxiv.org/html/2611.11971v1) · [会议录用页](https://sp2027.ieee-security.org/accepted-papers.html)
- **Harness-Zero: Harness Distillation via Agent-as-Harness**，Haoran Ye 等，2026-11-18 修订，arXiv v2 预印本。在 SpreadsheetBench、AppWorld 和 USPTO 上，作者将专用 harness 指导下的修订轨迹蒸馏到学生模型。在固定简化 harness 下，三个领域的宏平均任务成功率从 23.3% 提升至 44.3%。方法依赖有能力的审查模型和额外训练，收集阶段需要额外模型调用。它适合持续优化一个自有模型的场景，作为校园助手现阶段的研究参考。 [全文 §4–5](https://arxiv.org/html/2609.24974v2)
- **TTHE: Test-Time Harness Evolution**，Jun Nie 等，2026-11-04 修订，arXiv v3 预印本。研究用未标注轨迹演化执行程序，六个基准上改善了固定 ReAct 基线。作者指出，执行通过与候选结果一致仍可伴随语义错误。校园助手可借用从错误轨迹定位修复点的思路，由代码评审和状态断言验证修复。运行时演化留作研究。 [全文 §5–6](https://arxiv.org/html/2607.08124v3)
- **Event-based Design Abstractions for Agent Harnesses**，McCoy Becker 等，2026-06-15 在 PLDI 2026 的 PAgE workshop 报告。公开会议信息描述了通过持久的追加式事件协调各职责，以及一个 Python 实现，未给出性能比较。当前可使用精简的会话级运行事件，跨进程恢复出现明确需求后再考虑持久化回放。 [SIGPLAN 官方议程及摘要](https://pldi26.sigplan.org/details/page-2026-papers/9/Event-based-Design-Abstractions-for-Agent-Harnesses)

## 开源实现参考

| 项目 | 已核对的实现 | 对 UniLife OS 的用途 |
| --- | --- | --- |
| Pi | 将多供应商协议、工具循环和 CLI 分成各自包。运行权限由进程与外部隔离设施决定。 [源码说明](https://github.com/agentic-labs/pi-mono#pi-agent-harness) | 参考小型模型适配层和有界循环。校园业务工具由应用管理。 |
| OpenCode | 有自定义 API 地址与模型配置，权限规则按操作和资源匹配。 [源码](https://github.com/anomalyco/opencode) · [供应商](https://opencode.ai/docs/providers/) · [权限](https://opencode.ai/docs/permissions/) | 参考用户可编辑模型连接和应用控制动作的设计。 |
| LangGraph / Deep Agents | LangGraph 按线程保存检查点。Deep Agents 提供上下文管理、可替换工具和执行环境。 [检查点](https://docs.langchain.com/oss/python/langgraph/persistence) · [Deep Agents](https://github.com/langchain-ai/deepagents) | 若出现跨请求的长任务、暂停确认后继续或进程重启后恢复，可评估接入。 |
| OpenAI Agents SDK | 跟踪可以记录模型生成、工具调用与审批，提供敏感数据控制。 [源码](https://github.com/openai/openai-agents-python) · [追踪文档](https://openai.github.io/openai-agents-python/tracing/#sensitive-data) | 参考本地事件字段和脱敏方式。当前页面可用会话内的有限记录定位故障。 |
| OpenHands Software Agent SDK | 提供 Python、TypeScript 和 REST 接口，以及本地与临时隔离工作空间。 [源码说明](https://github.com/OpenHands/software-agent-sdk) | 如果未来新增执行代码的能力，再评估隔离式工作空间。 |
| HarnessX | 研究实现提供生命周期钩子、可组合处理器和基于轨迹的候选验证。 [源码](https://github.com/Darwin-Agent/HarnessX) · [作者项目页](https://darwin-agent.github.io/HarnessX/) | 参考用同一组任务复测局部改动。校园工具较固定，当前接口规模可以保持小。 |

## 落地和验证

1. **连接由会话决定。** 用户选择 Base URL、模型和密钥后，每次运行读取一份连接配置快照。连接测试采用独立的最短请求。另用离线协议样例测试工具往返、回复截断和非标准响应。若适配 DeepSeek 思考模式，按其文档将所需扩展字段保留在该适配器的请求周期内。 [DeepSeek 思考模式文档](https://api-docs.deepseek.com/guides/thinking_mode/)
2. **运行时控制执行边界。** 维护模型轮次、工具次数、输出大小和超时预算。未知工具、非对象参数、错误 JSON 与空模型响应有明确的终止或修正路径。同一次工具调用的 ID 重复出现时复用已知结果。写入超时或结果未知时，先查看业务状态，再判断是否允许重试。
3. **上下文保留业务事实。** 优先给模型与当前问题有关的结构化数据，保留同一批工具请求及结果的关联。课表导入进入确定性的预览和提交路径，学期起始日期、单双周与数据来源由应用直接保存。外部课表内容只作为业务数据读取。
4. **本地记录运行结果。** 每次运行可记录模型标识、轮数、工具名、工具状态、耗时和结束原因。密钥、教务凭据、Cookie、原始工具参数与内容留在各自需要的处理路径，遥测采用最小字段。业务工具返回关键状态，供应用判断是否实际写入。
5. **用状态断言验证用户任务。** 固定一份带单双周的课表和一份待办数据。预期结果包括下周课程准确、切换模型后多工具调用可用、同一调用重放只产生一次写入、供应商报错时不误报成功。分别统计有效结束率、业务状态通过率、延迟与 token 数，记录模型和运行配置后再比较改动前后。 [Harness-Bench 的任务验证](https://arxiv.org/html/2605.27922v2#S3.SS3)
