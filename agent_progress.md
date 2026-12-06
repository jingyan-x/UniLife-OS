# UniLife OS 接手记录

## 2026-12-06 · Stage 5 深理工课表同步

- React「精力日程」新增「同步深理工教务」。默认 `SUATAdapter` 与旧版 Streamlit 共用表格解析和默认浏览器回环桥接；学校登录由浏览器处理。本机 API 和单文件 Sidecar 提供同一份可下载的扩展。考试、成绩仍待脱敏样本。[适配器](backend/app/tools/suat_edu/adapter.py) · [操作步骤](docs/使用指南.md#深理工教务同步)
- 学期按第一周周一划分。教务时段带来源、课程和学期标识，按教学周或具体日期落入 SQLite。重复刷新保持记录 ID 和业务版本不变；含移除的变更先展示差异，预览后如有其他写入需核对新版本。缺时钟的节次可在当前同步中补全。空结果、坏行或取消同步保留上次课表。[同步与提交](backend/app/tools/suat_edu/sync.py)
- 后端验收覆盖单双周、离散节次、单次调课、跨学期隔离、同 ID 的手工记录保护和取消后的完整性。确定性测试用两小时的两学分课和一小时手工课作基线，自习余量为 93 小时；排程把原本可在 09:00 开始的任务放到课后 11:00。[后端用例](backend/tests/test_suat_import.py)
- 最终回归为后端 40 项、Edge 工作台 7 项、原 Streamlit 141 项全部通过，前端生产构建通过。Edge 加载本机 API 提供的真实扩展，在模拟的已登录教务页上核对重复刷新、调课预览过期、取消和学期网格时钟。独立 Windows exe 在 53062 端口通过真实回环接口接收测试课表；53188 重启后读回两次上课记录，53291 切换目录后无上次学期设置。未使用真实学生账号。[浏览器验收](frontend/tests/test_workbench.py) · [成品验收](backend/packaging_tests/test_sidecar.py)

## 2026-12-06 · React 连续对话与偏好记忆

- React 工作台保留统一投喂栏，右侧助手可收起、新建会话或切回历史。聊天把当前工作视图和选中周传给 Agent；工具通过 SSE 展示执行状态，涉及排程、资产入库或材料导出的写入继续走原审批。左侧视图在业务写入或记忆决定后自动更新。
- SQLite 分开保存会话、对话轮次和记忆候选。原话和公开回复可在重启后读回。快模型从本轮原话提取候选，用户可以记住、忽略或撤销；每个决定按条目 ID 更新。已确认的固定时段进入日程、冲突检测和排程求解，也会扣除负载试算中相应的可用时间。[接口与上下文预算](docs/API_CONTRACT.md)
- 浏览器实际输入「我周三晚上要训练」，确认后周视图出现 18:00–21:00 的训练，刷新后继续追问上一轮内容，再从历史会话撤销并核对时段消失。另一用例从聊天上传证明，核对确认前资产库为空、确认后左侧资产卡出现。后端用例另覆盖同一工具的确认与取消、撤销后的空档、跨午夜的作息、未获原文支持的候选和提取服务离线。[后端测试](backend/tests/test_chat.py) · [浏览器测试](frontend/tests/test_workbench.py)
- 最终验收为后端 36 项通过（原 31 项和新增 5 项），Edge 6 项通过（原 4 项和新增 2 项），TypeScript 检查与 Vite 生产构建通过。独立 Windows exe 在 55281 端口通过本机模拟模型完成聊天并记住获奖事实，在 55300 重启后读回同一条回复与已保存的记忆；55310 切换到另一目录后会话列表为空。旧版 140 项通过，1 项教务扩展测试因缺指定 Chromium 跳过。以上模型测试均未调用付费服务。

## 2026-12-06 · Monorepo Stage 4 桌面后端已验收

- 开发启动器和 Windows 独立后端使用同一个本机入口。`UNILIFE_PORT` 选择监听端口，`UNILIFE_DATA_DIR` 选择 SQLite 和文件所在的目录。Edge 实测一键开发启动可以连到自定义端口 54374，跨源健康检查、断线重试、相对目录落盘都通过。
- [构建脚本](backend/build_sidecar.py) 将后端和运行依赖打成单个可执行文件。第一次脱离源码启动时发现 Logfire 需要读取 Pydantic 校验器的源码，构建脚本已显式收录这个模块的源文件。[成品验收用例](backend/packaging_tests/test_sidecar.py) 会从单独的目录启动成品，核对 SQLite 记录、上传原文、SSE、试算和重启隔离。
- Windows x64、Python 3.12.14、PyInstaller 6.22.3 的单文件成品实际启动了三次。端口 53969 将测试资料和附件写入「用户资料 A」，只读打开 SQLite 核对了唯一 ID，上传文件逐字节一致。端口 53985 重启读回同一 ID，端口 53995 切到「用户资料 B」时资料查询返回 404。三次健康检查均为 200，本地 TestModel 返回试算建议，运行结束后安装目录只有 exe。
- 后端 31 项、Edge 工作台 4 项、打包成品 1 项全部通过。原 Streamlit 五页冒烟通过，140 项回归通过，1 项既有教务扩展用例因缺少指定的 Playwright Chromium 跳过。本次交付 Windows 后端 Sidecar，桌面窗口和安装程序属于后续集成。
- 对话入口继续保留在 Streamlit 的「AI 对话」页。React 工作台当前接收任务。后续产品需求是让多轮聊天与工作视图并存，并能把聊到的长期偏好转成可查看、可修改的记录。

## 2026-12-06 · Monorepo Stage 3 工作台

- React 工作台沿用米色、酒红、灰绿和圆环，复用校园助手插画。统一投喂栏支持粘贴文字和截图、拖放与选文件，执行进度和审批集中在右栏，手机上以抽屉打开。任务等待审批期间可以刷新同一标签页继续办理。
- 通知视图区分正式截止和建议前置日期，可跳至对应周、勾选待办或发起逾期重排。课程与考试可录入和修改。资产视图显示字段来源与缺件，获批后可下载 ZIP。负载视图按现有日程与滑块数值实时试算，点「听取取舍建议」才请求模型建议。工作台操作和 SSE 结果使用结构化契约。[接口契约](docs/API_CONTRACT.md)
- Edge 在临时数据库上实际完成三条流程，共四个用例。通知先取消并核对零写入，再刷新、从手机宽度的抽屉确认，核对盖章待办与正式截止任务的依赖。Word 和 Excel 分别经历缺证、拖入 PDF 证明、确认字段、下载 ZIP，打开成品核验填充值、原件字节与合并 PDF 文本。推演用浏览器录入的两小时、两学分课程作为基线，再增加每周 2.5 小时，核对自习余量从 94 降至 91.5 小时，正式日程保持一致。[浏览器用例](frontend/tests/test_workbench.py)
- Vite 生产构建与 TypeScript 类型检查通过，后端 23 项通过。原 Streamlit 五页冒烟通过，140 项回归通过、1 项既有教务扩展用例因缺 Playwright Chromium 跳过。浏览器运行真实前后端，模型边界使用 FunctionModel 并禁止外部模型请求。Stage 4 桌面打包等待下一阶段确认。

## 2026-12-06 · Monorepo Stage 2 已验收

- 新后端的 Pydantic AI Harness 使用 `UniLifeDeps` 和 `RunContext`。快模型做路由和提取，强模型做拆解、字段映射和建议。指令按任务固定，长输出按运行隔离落盘并支持分段回读。
- FastAPI 已开放 [v1 接口](docs/API_CONTRACT.md)。审批使用 `asyncio.Event` 挂起业务步骤，记录决定并复核 SQLite 版本。真实回环 HTTP 测试覆盖客户端在审批时断开、单独 POST 确认、带游标重连及只写一次。取消、决定冲突、旧版本、超时和重启后的回执重读另有验收。
- 四个引擎按顺序接入。通知按画像过滤并以原文核验 DDL 和前置步骤。日程按加权分钟、依赖和恢复缓冲安排，长任务带微启动，逾期重排保留原截止。资产追加版本到 `assets.json`，确认 Diff 后填写 DOCX/XLSX、按规则命名并合并 PDF、打包 ZIP。What-if 的前后值与差值在本机计算，建议单独走强模型。
- 后端 23 项通过，测试禁止真实模型请求，使用 TestModel / FunctionModel 与临时 SQLite、真实文档和文件回读。确定性样例自习余量为 94 → 89 小时，高负荷天数为 0 → 1；试算没有写入任务和日程。旧工作台 140 项通过，1 项教务扩展测试仍因缺少配套 Chromium 跳过。
- 新后端以单个本地进程运行。SSE 可在同一进程内重连，进程重启会结束未决审批。真实商业模型的理解效果和扫描页识别质量尚未实测。本轮停在 Stage 2，Stage 3 工作台等待确认。

## 2026-12-06 · Monorepo Stage 1 已验收

本次按新的四阶段迁移计划交付独立的 `backend/` 和 `frontend/`。新后端仅开放 `GET /api/health`。五个领域模型、REST 请求与响应以及七种 SSE 事件的约定在 [接口契约](docs/API_CONTRACT.md)。React 页面从本机 5173 端口直接请求 8000 端口。

- Git Bash 实际运行 `bash scripts/dev.sh`，两个进程同时启动。Edge 验证了健康响应、指定来源的 CORS 响应头、模拟断线与重试恢复。修复 Windows 虚拟环境启动器的子进程清理后，连续两次启动、停止并检查两个端口释放成功。
- 独立后端 6 项测试通过，TypeScript 和 Vite 生产构建通过。独立环境已验证 `pydantic-ai` 1.107.11 的 `Agent` 和 `RunContext` 可导入，无需模型密钥。
- 旧工作台隔离回归为 140 项通过、1 项既有教务扩展测试因缺少 Playwright Chromium 跳过。
- 当前停在 Stage 1。后续经确认后按新计划进入 Stage 2。下方的 P1 编号属于原 Streamlit Harness 路线图。

## 2026-12-06 · P1-01 完成

- 通用、视觉、规划、提交检查和公告工具共 50 项，全部通过 [同一注册表](agent/schemas.py) 绑定输入 Schema、处理器、作用范围和权限元数据。对话请求和 MCP descriptor 都从这个定义投影。保留通用工具的 29 个名称、顺序、描述和原有字段契约。
- 先写验收并确认失败。原预算工具对嵌套错误不能指出具体字段，模型也没有统一的 MCP catalogue 可用。修复后用真实任务入口验证缺字段、布尔值冒充数字、未知成员、嵌套枚举与合法修正，另对照模型实际收到的 OpenAI 参数和 MCP `inputSchema`。50 份 MCP 输入 Schema 通过 Draft 2020-12 元 Schema 检查。 [注册与预算验收](tests/test_planning_tasks.py) · [提交任务验收](tests/test_submission_check.py)
- 最终 `python scripts/verify_baseline.py` 五个页签冒烟通过。pytest 收集 141 项，140 项通过，1 项仍因缺浏览器二进制跳过。通用聊天和专项任务继续使用原来的写入及确认流程。MCP 注解只描述当前行为，共用提醒扫描的通用查询保守标为可写，真正的执行权限门禁归 `P1-03`。
- [路线图](features_roadmap.json) 只将 `P1-01` 标记为通过。后续接力项为 `P1-02`。

## 2026-12-06 · Phase 0 完成

- 从干净的 `main` 开始，审计基线 `e0eb59c37468f9a1ffac370521a52bd9ee8c5fd8`。127 个跟踪路径按执行、业务与 UI、文档与测试分工通读或验证格式。在审计报告中保留逐文件范围、缺陷账本及验证边界。 [审计报告](docs/AUDIT_REPORT.md)
- 初始化 24 个 Feature，包含当前阶段、依赖、测试步骤和布尔验收结果。每项初始为 `passes: false`。Phase 0 是工程初始化，应用实现与 Phase 1 尚未改动。 [路线图](features_roadmap.json)
- 增加 `python scripts/verify_baseline.py`。默认先用隔离数据启动五个工作台页签，再跑全量 pytest。`--serve` 从本机启动应用，`--serve --demo` 使用现有演示模式。 [启动与基线入口](scripts/verify_baseline.py)
- 最终基线在 Windows / Python 3.12.14 上通过五页冒烟，pytest 收集 139 项，138 项通过，1 项跳过。跳过项使用解包的教务扩展，需要 Playwright Chromium。Edge 上的模拟教务登录、回环桥接与 Stub 模型协议测试通过。另实测 Streamlit 健康端点为 `200 ok`，三项 PWA 静态资源返回 200。
- 优先开放项为工具注册分裂、通用写入缺统一确认、个人模式混入样例数据。实际教务账号、商业模型、Tavily、视觉接口与 PWA 离线安装留待授权环境实测。 [缺陷账本](docs/AUDIT_REPORT.md#缺陷与后续账本)

## 原 Streamlit Harness 路线的接手说明

1. 读这份记录、`git log -5` 和 [路线图](features_roadmap.json)，先运行 `python scripts/verify_baseline.py`，区分既有跳过与新增回归。
2. 从 `P1-02` 开始，先验收按任务、状态和附件披露工具的行为。以 [`agent/schemas.py`](agent/schemas.py) 的注册表为唯一工具来源，对照 [`ui/chat.py`](ui/chat.py) 和 [`agent/planning_tasks.py`](agent/planning_tasks.py) 的现有入口。保留明确的任务选择和已验证的确认流程。
3. 只处理这一项。单项与基线验收通过后，在路线图标记通过，在此记录改动、测试结果和下一项，再单独提交。 [Anthropic 长时程工程方法](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents)
