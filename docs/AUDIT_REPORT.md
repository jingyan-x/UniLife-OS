# UniLife OS Phase 0 审计报告

审计日期为 2026-12-06（北京时间）。基线是 `main` 的 `e0eb59c37468f9a1ffac370521a52bd9ee8c5fd8`，开始时工作区干净。审计覆盖该提交的 127 个跟踪路径。新增的 Phase 0 文件另行验证。路线图各项初始为 `passes: false`。 [路线图](../features_roadmap.json) · [接手记录](../agent_progress.md)

## 结论

UniLife 已经有可续做的校园任务。提交检查、报名试算和调课会形成可核对的草稿，部分流程在确认时重读课表或账本，并返回稳定回执。通用对话仍是一轮同步模型工具循环。当前发布形态是 Streamlit 单机工作台，生产化的关键缺口在统一执行权限、可恢复执行状态、真实数据来源和可重复验证。 [通用工具循环](../agent/harness.py) · [专项确认](../agent/planning_tasks.py#L278) · [材料检查确认](../agent/submission_task.py#L245)

最先做 `P1-01`。现有 Schema、展示名、处理器与专项任务各有装配代码，需要先对齐实际执行入口。之后以同一个注册表落实权限，确认哪些查询真的没有写入副作用，再开放并发。Phase 0 到此为审计和基线，问题的修复归到后续 Feature。

## 从哪进，数据存在哪

| 路径 | 基线实现 |
| --- | --- |
| 启动与交互 | `app.py` 启动 Streamlit。`ui/layout.py` 挂载 AI 对话、数据看板、财务账本、运动训练和机会日历。产品操作在 UI 内。`tools/reset_demo.py` 是独立的演示数据重置 CLI。 [入口](../app.py#L20) · [页面](../ui/layout.py#L14) · [重置](../tools/reset_demo.py) |
| 模型与工具 | `modules/chat_engine.py` 经 OpenAI 兼容 Chat Completions 调模型，`agent/harness.py` 校验和执行。通用注册有 29 个工具，包含 4 个随图片开放的工具。报名、组会、预算、健身和提交检查有各自的 Schema 与任务上下文。 [客户端](../modules/chat_engine.py) · [通用注册](../agent/__init__.py#L15) · [专项入口](../agent/planning_tasks.py#L42) |
| 数据与任务 | 本地 JSON 保存课表、生活记录、对话、专项任务和提醒。持久化层用进程内 `RLock` 和临时文件替换。部分操作用任务版本和回执拒绝陈旧写入。演示文件与个人文件路径分开。 [存储](../modules/persistence.py#L20) · [原子写入](../modules/persistence.py#L109) · [任务版本](../agent/task_runtime.py#L19) |
| 外部与后台 | 按显式主题请求 Tavily 搜索，机会日历可跟踪已授权关注的官网。教务导入有本机浏览器扩展与回环桥接。主动提醒以 UI、工具和会话内定时刷新触发。 [搜索](../modules/public_requirements.py) · [本机桥接](../modules/suat_browser_bridge.py#L23) · [日历刷新](../ui/opportunities.py#L37) · [提醒调度](../proactive/engine.py#L37) |
| 依赖和历史 | Git 基线有 40 个本地可达提交。早期单文件 UI 已拆成页面、领域与执行层，`b358e43`、`4689e11` 两次主要功能提交奠定当前架构。环境为 Windows / Python 3.12.14，Streamlit 1.67.0、OpenAI Python SDK 3.60.0、pytest 9.2.0、Playwright 1.65.2 和 Pillow 13.0.0。依赖声明使用版本下限。 [依赖](../requirements.txt) · [测试配置](../pytest.ini) |

## 五个审计维度

### A. 自主执行与状态闭环

通用对话按模型返回的工具调用执行并回传，结束条件由模型答复和时间、轮数与调用预算控制。专项任务将草稿、保存结果、来源和版本持久化，确认会再次验证输入，具备业务闭环。执行器没有统一的 `Plan → Act → Observe → Verify` 状态与运行终态记录，进程中断时也没有统一的继续点。 [通用循环](../agent/harness.py#L48) · [专项状态](../agent/planning_tasks.py#L67) · [确认](../agent/planning_tasks.py#L278)

主动提醒有规则、去重和已读状态。官网跟踪依赖 Streamlit 会话内的 `fragment`，持续检查最多一条当次到期的关注事项。当前没有关闭 UI 后继续运行的服务，也没有日程导入后统一派发冲突事件的入口。 [提醒规则](../proactive/rules.py) · [刷新入口](../ui/opportunities.py#L37) · [复查节流](../agent/opportunity_tools.py#L121)

### B. 并发、自愈与权限

每批模型调用依次执行。`75s` 的回合预算在调用前检查，同步工具本身没有由 Harness 控制的可取消超时。异常和返回错误采用多种格式，有限自愈尚未形成统一策略。用 Stub 模型验证了同参数的写工具返回软失败后，该失败仍可能被当成已执行结果复用。嵌套对象的 `required` 和成员类型也未被通用校验完整检查。 [调度与预算](../agent/harness.py#L61) · [参数与去重](../agent/harness.py#L157) · [类型校验](../agent/harness.py#L197)

权限最明显的断点在两条执行路径。专项变更有版本、草稿和确认回执，通用对话依赖提示词判断用户意图，业务工具可以直接写入。一个工具名还能代表不同风险的操作，例如 `update_travel` 既修改字段，也能重建行程并清空相关记录。注册表要认得具体操作，执行器要独立落实权限。普通查询完成后也会触发可能落盘的提醒扫描，因而不能按 `query_` 名称直接列入并发白名单。 [通用分派](../agent/executor.py#L26) · [旅行操作](../agent/tools/travel.py#L237) · [重建行为](../modules/persistence.py#L561) · [后置扫描](../agent/executor.py#L43)

### C. 上下文、缓存与记忆

当前会保留近期完整回合、校验工具调用和回复配对，并把消息序列化后限制在 32,000 字符。普通提示词的日期跨天变化，专项 System 消息含分钟级时间和可变任务状态，工具列表还随图片、公开搜索和任务变化。固定输入的 Stub 对比证实了 System 前缀变化。仓库没有缓存用量测量，因此本报告只判定前缀不稳定，实际命中率由适配器和供应商验证。 [通用提示词](../prompts/system_prompt.py#L4) · [专项提示词](../agent/task_runtime.py#L24) · [请求裁剪](../agent/harness.py#L124) · [Anthropic 缓存诊断](https://platform.claude.com/docs/en/build-with-claude/cache-diagnostics)

通用工具超过 3,000 字符的部分会被截断，不能通过统一引用找回原文。材料与公告的专用读取已有来源编号和分段能力。通用历史保存最近 50 条，专项保存最近 12 条对话消息。业务 JSON 整体原子写入时保留的是这段有限视图，未建立 append-only 会话和画像、规则、事件级记忆。当前没有实际观测到模型反复重写一段长记忆的现象，后续用带 ID 的增量防止这种退化。 [工具结果](../agent/harness.py#L107) · [材料分段](../agent/submission_task.py#L141) · [会话存储](../modules/persistence.py#L283) · [ACE 论文](https://arxiv.org/abs/2510.04618v3)

执行轨迹目前以工具结果和最近调用诊断为主，业务时间、Token、缓存、每步状态与错误归因没有统一记录。通用聊天还会保存压缩过的照片预览和工具结果。后续 Trace、附件以及工具输出落盘需要各自的保存范围和访问控制，不能照搬聊天历史内容。 [客户端](../modules/chat_engine.py#L12) · [诊断](../agent/executor.py#L60) · [聊天存档](../ui/chat.py#L108)

### D. 校园场景差异化

当前最有区分度的流程已经能在本机验证。材料预检能把原文规则、PDF/ZIP、本地身份检查和分组增量复查串起来。机会日历能先关注尚未公布的节点，等待核对后写日历。报名试算会分别识别校内审核与正式截止，在课表和已确认安排之间找连续空档，改期时可更新原待办。教务同步和组会回填把学校数据、学生自己的安排和共同时间接起来。 [产品演示](../README.md#产品演示) · [材料指纹](../agent/submission_task.py#L87) · [排程](../modules/opportunity_plan.py#L32) · [教务文档](使用指南.md#导入课表)

现有功能的两项判断依据需要补强。正常个人模式的空白数据仍会出现 7 个样例待办、3 个样例考试和 1 份样例旅行，考试提醒也会采用这一来源。公告草稿能核对引文存在，日期解析却没有绑定同一条证据。隔离 Mock LLM 用写着 12 月 7 日的引文提交了 12 月 8 日的草稿，草稿被受理，仍需人工确认。开始主动行动前要清理数据来源，并让提取的时间与原文可核对。 [样例合并](../modules/mock_data.py#L32) · [考试提醒](../proactive/rules.py#L77) · [草稿验证](../agent/opportunity_tools.py#L31)

### E. 端到端验证与门禁

有可运行的本地端到端基线。测试通过 Streamlit AppTest 操作页面并读取持久化结果，Harness 用真实 OpenAI SDK 请求本机 Mock HTTP，教务测试用浏览器和模拟校页。仓库原基线没有已跟踪的 CI 工作流、依赖锁或一键基线命令。`test_rule_exception_does_not_break_others` 修改 `rules.ALL_RULES`，但引擎运行时用的是导入时别名，断言也不能确认异常规则实际执行。该盲点已登记。 [协议测试](../tests/test_harness.py#L18) · [专项页面测试](../tests/test_planning_tasks.py#L87) · [规则异常测试](../tests/test_proactive.py#L175) · [规则绑定](../proactive/engine.py#L19)

## 新需求与当前实现的对照

| 要求 | 基线判定 | 对应验收项 |
| --- | --- | --- |
| 统一注册、MCP descriptor、最小工具集 | 局部有 Schema 和按入口裁剪，通用和专项注册分散，尚无统一投影。 | `P1-01`、`P1-02` |
| 状态机关联计划、执行、观察与验证 | 尚未实现统一状态机，已有可保存专项任务与确认回执。 | `P1-05` |
| 代码级权限、自愈和降级 | 通用路径缺统一权限。异常捕获已做，结构化重试与降级未贯通。 | `P1-03`、`P1-04`、`P1-06` |
| 主动发现 DDL 与日程冲突 | 已有提醒和会话内公告轮询，缺持久化事件入口和统一冲突通知。 | `P1-07`、`P1-08` |
| 静态前缀、追加式历史 | 消息裁剪已实现。已确认 System 前缀变化，聊天历史保存在有限 JSON 视图。 | `P2-02`、`P2-03` |
| 只读批处理与异步并发 | 通用循环串行，查询路径存在副作用。 | `P2-04` |
| 通用工具长输出落盘与分段 | 专项来源可分段。通用结果截断后没有回读引用。 | `P2-05` |
| ACE 增量记忆与持续计划 | 有分域数据和专项草稿，无统一的条目增量、事件重放与 `current_plan`。 | `P2-06`、`P2-07` |
| fast/strong 路由与结构化 Trace | 对话模型和视觉模型可分别配置，通用运行没有按决策复杂度选模型，已有诊断缺用量与缓存项。 | `P2-01`、`P2-08`、`P2-09` |
| 多源通知与精力预算重排 | 现有公告跟踪、单次调课、报名试算可复用。多源冲突合并和精力重排待建。 | `P3-01`、`P3-02` |
| 微行动与逾期重排 | 当前有任务待办和到期提醒，微行动拆解与逾期重排待建。 | `P3-03`、`P3-04` |
| 小组作业协调与 What-if | 已有时段回填和个人单事项试算，成员分工、进度和选不同安排的容量比较待建。 | `P3-05` 至 `P3-07` |

对 `WRITE_CRITICAL`、`asyncio.gather` 和 `current_plan` 在 `agent/` 运行了 `git log -S`，基线可达历史无命中。该检查用于辅助定位实现，现状判定以逐文件审阅为准。

## 缺陷与后续账本

所有条目仍开放。相近改动归给一个 Feature，每个 Feature 单独验收。

| ID | 确认方式 | 问题、影响与归属 |
| --- | --- | --- |
| `AUD-01` | 代码 | 通用和专项注册有多套来源，嵌套对象校验不完整。先建立统一契约。`P1-01` |
| `AUD-02` | 代码 | 通用工具直接落盘，旅行重建与普通编辑共用工具名。关键动作的确认由执行器覆盖所有入口。`P1-03`、`P1-04` |
| `AUD-03` | Mock、代码 | 通用运行状态不可恢复，同步工具可拖过预算，软失败被记录为可复用结果。失败时需可恢复且便于定位。`P1-05`、`P1-06` |
| `AUD-04` | 空数据探针 | 个人模式混入样例待办、考试和旅行。会把合成事实带进主动提醒。`P1-07` |
| `AUD-05` | 代码 | 主动扫描没有闭应用运行或统一事件入口，现有日程候选与确认检查覆盖的占用范围也不同。`P1-08`、`P3-02` |
| `AUD-06` | Mock 请求 | 日期或任务变化使 System 前缀变动。通过请求前缀对照与服务商用量字段验证修复。`P2-01`、`P2-02` |
| `AUD-07` | 代码 | 有限会话视图即持久记录，且文件锁只覆盖同进程。保留历史、追加事件与并行写入策略需分别验收。`P2-03`、`P2-06`、`P2-07` |
| `AUD-08` | 代码 | 串行执行及查询后置提醒写入限制安全并发。先厘清读取的副作用再并发。`P1-03`、`P2-04` |
| `AUD-09` | 代码 | 长结果无通用回读，现有会话存图和工具结果。新增落盘和 Trace 时验证任务隔离、保留期限和脱敏。使用指南也需区分主动搜索与官网复查时使用的标题和 URL。`P2-01`、`P2-05` |
| `AUD-10` | Mock、代码 | 引文时间可与草稿时间不同。需测试同一原文、同一批次与日期时区规范化。`P3-01` |
| `AUD-11` | 代码、版本清单 | 异常规则测试未触发应有异常，Pillow 为直接导入却借传递依赖安装，缺锁和 CI。完整扩展和 PWA 测试有环境差距，Service Worker 激活时会清理同源其他名称的缓存。都影响发布复现。`P2-09` |
| `AUD-12` | 代码、文档 | `AGENTS.md` 与 `CLAUDE.md` 仍有旧工具数量、全量注入和重构入口。当前根提示词的运动目标范围也与校验器不同。按涉及的 Feature 同步执行契约及文档。`P1-01`、`P2-02` |

这些欠账保留了确认和本地演示的现有边界。`AUD-02` 和 `AUD-04` 阻止开放无人值守的副作用。`AUD-06` 与 `AUD-09` 阻止声称有已量化的缓存收益或可跨任务使用的通用记忆。

## 验证入口与实测范围

```text
python scripts/verify_baseline.py
python scripts/verify_baseline.py --serve
python scripts/verify_baseline.py --serve --demo
```

默认模式禁用 `.env` 和外部模型、视觉与搜索所用的密钥，先用临时数据启动五个工作台页签，再执行完整 pytest。`--serve` 走现有应用入口并绑定回环地址，`--demo` 使用现有演示模式。测试用到本机回环，运行环境需允许本地 HTTP。安装依赖使用 `python -m pip install -r requirements.txt`。

| 入口 | 本轮证据与范围 |
| --- | --- |
| 启动与演示 CLI | 一键脚本跑通五页冒烟。回环 `/_stcore/health` 返回 `200 ok`。现有测试验证重置演示数据时个人记录保留。 [CLI 测试](../tests/test_demo_isolation.py#L12) |
| 通用对话、模型和图像 | Mock HTTP 实际经过 SDK，覆盖参数拒绝、写入重放、切换接口与工具结果配对。图像工具使用夹具。真实模型的协议差异、缓存和视觉结果待实测。 [协议测试](../tests/test_harness.py) · [视觉测试](../tests/test_vision.py) |
| 材料、机会和报名试算 | AppTest 跨轮操作与真实本地 PDF/ZIP 判定。公告、搜索和视觉回复用 Mock。学校通知和供应商可用性需在授权环境实测。 [材料测试](../tests/test_submission_check.py) · [公告测试](../tests/test_opportunities.py) · [报名测试](../tests/test_planning_tasks.py#L87) |
| 课程、组会、运动、财务和旅行 | 课表 CSV/Excel/ICS 测试覆盖解析、持久化和工具查询，未操作课表 UI 上传控件。组会回填、调课确认、预算、财务 CSV、训练、侧栏待办和打包清单有 AppTest 或工具集成。 [课表测试](../tests/test_schedule_import.py) · [校园任务](../tests/test_planning_tasks.py) · [运动与财务](../tests/test_finance_fitness.py) · [旅行](../tests/test_travel_ui.py) |
| 教务与 PWA | Edge 运行模拟教务登录及课表测试，回环桥接测试通过。展开的 MV3 扩展用配套 Chromium 验证的测试因本机缺少该二进制跳过。PWA 的 `manifest.json`、`sw.js` 与 `offline.html` 均由本机 HTTP 返回 200。实际学校登录、PWA 安装和切断网络后的离线行为尚未实测。 [教务测试](../tests/test_suat_sync.py) · [Service Worker](../static/sw.js) |

Windows 基线共收集 139 项，138 项通过，1 项跳过。完整本地基线覆盖 Mock HTTP 与真实本地浏览器夹具，真实外部服务对应的用例留在开放账本中。

## 工程依据

- 依据 Anthropic 的 initializer 方法，先留下可执行启动命令、可验证 Feature 清单和接手记录，后续一次推进一项并提交。 [Effective harnesses for long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents)
- 将可靠的持久任务状态与可裁剪的模型上下文分开。此次先记录接口与验收，后续继续沿用 Python 和现有用户入口。 [Scaling Managed Agents](https://www.anthropic.com/research/managed-agents)
- MCP 的工具 Schema 用于兼容描述与投影，权限由 UniLife 的执行器负责。 [MCP Tools 规范](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2026-07-28/server/tools.mdx)

## 逐文件覆盖账本

对照基线 Git 树中的 127 个跟踪路径。文本项记录通读的行号范围，图片记录格式与尺寸检查。core 为执行与存储，product 为业务与 UI，spec 为规格与测试。个人运行数据与密钥不在这个范围。

| 基线路径 | 范围 | 已核对 |
| --- | --- | --- |
| `.env.example` | spec | 1–23 |
| `.gitignore` | spec | 1–26 |
| `.streamlit/config.toml` | spec | 1–18 |
| `AGENTS.md` | spec | 1–235 |
| `CLAUDE.md` | spec | 1–246 |
| `README.en.md` | spec | 1–136 |
| `README.md` | spec | 1–136 |
| `agent/__init__.py` | core | 1–28 |
| `agent/campus_task_tools.py` | core | 1–153 |
| `agent/executor.py` | core | 1–78 |
| `agent/harness.py` | core | 1–209 |
| `agent/opportunity_plan_tools.py` | core | 1–56 |
| `agent/opportunity_tools.py` | core | 1–178 |
| `agent/planning_tasks.py` | core | 1–331 |
| `agent/provider.py` | core | 1–92 |
| `agent/schemas.py` | core | 1–12 |
| `agent/submission_rules.py` | core | 1–53 |
| `agent/submission_task.py` | core | 1–260 |
| `agent/task_runtime.py` | core | 1–29 |
| `agent/tools/__init__.py` | core | 1–1 |
| `agent/tools/_validators.py` | core | 1–52 |
| `agent/tools/course.py` | core | 1–286 |
| `agent/tools/finance.py` | core | 1–187 |
| `agent/tools/health.py` | core | 1–215 |
| `agent/tools/todo.py` | core | 1–202 |
| `agent/tools/travel.py` | core | 1–370 |
| `agent/tools/vision.py` | core | 1–301 |
| `app.py` | spec | 1–28 |
| `config.py` | core | 1–31 |
| `docs/DesignPrompt.md` | spec | 1–421 |
| `docs/agent-design.en.md` | spec | 1–36 |
| `docs/agent-design.zh-CN.md` | spec | 1–36 |
| `docs/harness-research.md` | spec | 1–80 |
| `docs/screenshots/ledger-demo.webp` | spec | WEBP 390x500, format verified |
| `docs/screenshots/opportunity-plan-demo.webp` | spec | WEBP 1514x558, format verified |
| `docs/screenshots/submission-demo.webp` | spec | WEBP 1162x341, format verified |
| `docs/screenshots/training-demo.webp` | spec | WEBP 390x500, format verified |
| `docs/screenshots/workspace-demo.webp` | spec | WEBP 1360x880, format verified |
| `docs/screenshots/屏幕截图 2026-04-25 235856.png` | spec | PNG 2477x1285, format verified |
| `docs/使用指南.md` | spec | 1–45 |
| `docs/健身方案与代码审计.md` | spec | 1–52 |
| `docs/开发记录.md` | spec | 1–378 |
| `docs/技术方案文档.md` | spec | 1–980 |
| `docs/校园Agent任务编排设计.md` | spec | 1–100 |
| `docs/校园Agent竞品与产品机会.md` | spec | 1–166 |
| `docs/设计系统.md` | spec | 1–324 |
| `docs/重构规划.md` | spec | 1–367 |
| `integrations/suat/connect.js` | product | 1–14 |
| `integrations/suat/export.js` | product | 1–62 |
| `integrations/suat/manifest.json` | product | 1–18 |
| `integrations/suat/sync-worker.js` | product | 1–49 |
| `integrations/suat/timetable.js` | product | 1–89 |
| `modules/__init__.py` | product | Empty file |
| `modules/campus_planning.py` | product | 1–223 |
| `modules/chat_engine.py` | core | 1–42 |
| `modules/context_builder.py` | core | 1–129 |
| `modules/course_changes.py` | product | 1–66 |
| `modules/finance.py` | product | 1–315 |
| `modules/fitness.py` | product | 1–174 |
| `modules/fitness_plan.py` | product | 1–78 |
| `modules/mock_data.py` | product | 1–153 |
| `modules/opportunities.py` | product | 1–206 |
| `modules/opportunity_plan.py` | product | 1–124 |
| `modules/persistence.py` | core | 1–180, 181–365, 366–550, 551–742 |
| `modules/personal_timeline.py` | product | 1–54 |
| `modules/public_requirements.py` | core | 1–72 |
| `modules/schedule.py` | product | 1–88 |
| `modules/schedule_import.py` | product | 1–257 |
| `modules/seed_data.py` | product | 1–260 |
| `modules/suat_browser_bridge.py` | product | 1–111 |
| `modules/suat_sync.py` | product | 1–144 |
| `modules/submission_check.py` | product | 1–327 |
| `modules/submission_documents.py` | product | 1–232 |
| `modules/tools.py` | core | 1–16 |
| `modules/vision.py` | core | 1–237 |
| `proactive/__init__.py` | core | 1–14 |
| `proactive/engine.py` | core | 1–64 |
| `proactive/events.py` | core | 1–107 |
| `proactive/rules.py` | core | 1–215 |
| `prompts/__init__.py` | core | Empty file |
| `prompts/system_prompt.py` | core | 1–78 |
| `pytest.ini` | spec | 1–6 |
| `requirements.txt` | spec | 1–14 |
| `static/campus-companion.webp` | product | WEBP 480x480, format verified |
| `static/icon.svg` | product | 1–16 |
| `static/ledger-spot.webp` | product | WEBP 176x176, format verified |
| `static/manifest.json` | product | 1–18 |
| `static/offline.html` | product | 1–64 |
| `static/sw.js` | product | 1–29 |
| `static/training-spot.webp` | product | WEBP 176x176, format verified |
| `tests/conftest.py` | spec | 1–29 |
| `tests/test_campus_planning.py` | spec | 1–80 |
| `tests/test_chat_workout_ui.py` | spec | 1–137 |
| `tests/test_cross_feature_ui.py` | spec | 1–46 |
| `tests/test_dates.py` | spec | 1–80 |
| `tests/test_demo_isolation.py` | spec | 1–74 |
| `tests/test_finance_fitness.py` | spec | 1–144 |
| `tests/test_harness.py` | spec | 1–114 |
| `tests/test_opportunities.py` | spec | 1–189 |
| `tests/test_opportunity_plan.py` | spec | 1–42 |
| `tests/test_persistence.py` | spec | 1–155 |
| `tests/test_planning_tasks.py` | spec | 1–332 |
| `tests/test_proactive.py` | spec | 1–187 |
| `tests/test_schedule_import.py` | spec | 1–71 |
| `tests/test_suat_sync.py` | spec | 1–187 |
| `tests/test_submission_check.py` | spec | 1–377 |
| `tests/test_tools.py` | spec | 1–119 |
| `tests/test_travel_ui.py` | spec | 1–43 |
| `tests/test_vision.py` | spec | 1–251 |
| `tools/reset_demo.py` | spec | 1–22 |
| `ui/__init__.py` | product | 1–1 |
| `ui/campus_planning.py` | product | 1–150 |
| `ui/chat.py` | product | 1–228 |
| `ui/components.py` | product | 1–286 |
| `ui/dashboard.py` | product | 1–222 |
| `ui/finance_view.py` | product | 1–161 |
| `ui/fitness_view.py` | product | 1–142 |
| `ui/layout.py` | product | 1–35 |
| `ui/model_settings.py` | product | 1–109 |
| `ui/opportunities.py` | product | 1–249 |
| `ui/planning_tasks.py` | product | 1–304 |
| `ui/schedule_import.py` | product | 1–150 |
| `ui/sidebar.py` | product | 1–349 |
| `ui/styles.py` | product | 1–250, 251–500, 501–750, 751–1,000, 1,001–1,250, 1,251–1,350 |
| `ui/submission_check.py` | product | 1–150 |
| `ui/submission_task.py` | product | 1–138 |
| `ui/theme.py` | product | 1–46 |
