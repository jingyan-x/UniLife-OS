# UniLife 本地工作台 HTTP 契约 v1

React 通过 HTTP 访问本机 FastAPI。浏览器开发前端为 `http://127.0.0.1:5173`，API 默认在 `http://127.0.0.1:8000`。可用 `UNILIFE_PORT` 更换端口，开发启动器会将地址传给 Vite。显式配置时优先读取 `VITE_API_BASE_URL`，也兼容原有的 `VITE_API_ORIGIN`。开发服务接受端口 5173 上的 `127.0.0.1` 和 `localhost` 两个浏览器来源。桌面窗口通过 `get_backend_url` 取得该实例的地址。

React 工作台通过这些接口获取学生资料、通知、日程、资产和试算结果。顶部投喂栏接收文字、粘贴的图片和拖入的文件，桌面右栏和手机审批抽屉订阅同一执行流。运行中的 `/docs` 和 `/openapi.json` 可查看路由。[Pydantic 模型](../backend/app/models/contracts.py) 定义字段、枚举和约束。业务 ID 使用 UUID，日期用 ISO 8601，时刻带 UTC 偏移。校园日界线使用北京时间。

## 领域模型

聊天任务的工具目录、审批、回执类型以及浏览器与本机的分工见[聊天执行架构与能力表](chat-harness.md)。

| 模型 | 字段与含义 |
| --- | --- |
| StudentProfile | `id, grade, college, major, goals, daily_energy_budget`。可选 `political_affiliation` 由学生主动填写，用于核对通知适用条件。精力预算以加权分钟计。 |
| AssetItem | `id, file_id, title, kind, fields, created_at`。领域记录和原始上传文件各有自己的 ID。`fields` 存证书、成绩单、经历或证明上的字段。 |
| EnergyTask | `id, title, deadline, estimated_minutes, cognitive_load, micro_starter, depends_on`。负荷取 `low / medium / high`，预算权重分别为 1、2、3。启动动作含 `action, minutes`，最长 15 分钟，计入任务总耗时。依赖引用其他任务 ID。 |
| NoticeIntel | `id, title, is_relevant, relevance_reason, deadline, deadline_evidence, prerequisites`。相关通知可提出至多 3 步，每步附原文和建议提前天数。正式截止需引文中的明确日期与时刻支持。无关通知的前置步骤为空。 |
| WhatIfSimulationResult | `week_start, baseline, scenario, delta, assumptions, advice`。前后两组指标包含每周可用自习小时、高负荷天数、每周睡眠及休息余量小时。差值为假设情景减基线。`advice` 可为空，数值由确定性工具产生。 |

后端拥有 SQLite 和本地文件。上传、资产引用和下载都使用 ID。源码开发默认使用项目的 `data/workbench/`。独立可执行文件默认使用当前操作系统的用户数据目录，Windows 上是 `%LOCALAPPDATA%\UniLife OS\workbench`。两种启动方式都可用 `UNILIFE_DATA_DIR` 指定目录，相对路径以启动时的工作目录为基准。`assets.json` 是按资产 ID 追加版本的 JSON 数组。SQLite 保存每个 ID 的最新字段和日志已提交的位置。原始上传、导出包和按运行隔离的长输出分别存放在 `uploads/`、`exports/`、`outputs/`。

### 工作区边界

| 目录 | 负责的内容 |
| --- | --- |
| `backend/app/core`、`models` | 服务配置、跨接口共用的 Pydantic v2 数据模型。 |
| `backend/app/agents`、`tools`、`storage` | 分别承载 Pydantic AI 运行上下文、确定性工具、本机 SQLite 和文件操作。 |
| `frontend/src/api`、`types` | HTTP 客户端与前端使用的响应类型。 |
| `frontend/src/pages`、`components` | React 页面与可交互组件。 |

现有 Streamlit 应用仍从仓库根目录的 `app.py` 启动。新后端从 `backend/` 加载 `app.main:app`，两者各自使用独立的 Python 环境。

## REST

| 方法与路径 | 请求 | 成功响应 |
| --- | --- | --- |
| GET `/api/health` | 无 | 200 `{"status":"ok","service":"unilife","api_version":"1"}`。进程存活，调用无需模型密钥。 |
| POST `/api/upload` | `multipart/form-data`，单个二进制字段 `file`。原始截图、PDF、证书和模板均通过此入口进入。 | 201 `UploadReceipt`，含 `file_id, filename, media_type, size_bytes`。上传与确认导出是两个动作。 |
| GET `/api/assets` | 可选 `cursor` 和 `limit`（1–100，默认 50）。 | 200 `AssetPage`，`items` 和 `next_cursor`，末页游标为 null。 |
| GET / PUT `/api/profile` | PUT 提交 `StudentProfile`。可选 `name, student_id` 用于导出命名。 | 200 当前画像。通知匹配使用年级、学院、专业、目标和自填的资格信息。 |
| GET `/api/notices` | `is_relevant` 默认 true。可选 `cursor, limit`。 | 200，含 `archived_count, items, next_cursor`。 |
| PUT `/api/schedule/blocks/{block_id}` | 用户手工录入的课程或考试块，正文 ID 须与路径相同。课程可附 `course_id, credits`。 | 200 `ScheduleBlock`。 |
| PUT `/api/tasks/{task_id}/completion` | JSON `{"completed":true}` 或 false。 | 200 更新后的 `EnergyTask`。 |
| GET `/api/exports/{export_id}` | 使用确认导出后返回的 ID。 | 200 ZIP 文件。 |
| GET `/api/schedule` | 必填 `start, end` 日期，例如 `?start=2026-12-07&end=2026-12-14`。从起始日零点至结束日零点，单次 1–366 天。 | 200 `ScheduleView`。除任务与固定日程外，`blocks` 中的 `kind=preference` 是按已确认规则展开的时段。`conflicts` 列出与原安排的重叠。 |
| POST / GET `/api/chat/sessions` | 无正文。 | POST 创建会话并返回 201 与 `{id,title}`；GET 按创建顺序从新到旧列出会话。首条消息用作标题。 |
| GET `/api/chat/sessions/{session_id}` | 会话 ID。 | 200，含按顺序排列的 `turns` 和本会话的 `memories`。每轮有请求 ID、用户原文、公开回复、状态和可选工作台结果。 |
| GET `/api/chat/memories` | 无。 | 200，列出当前学生已确认的记忆。 |
| PUT `/api/chat/memories/{id}` | `{"decision":"remember"}`、`ignore` 或 `undo`。 | 200，返回更新后的条目。重复相同决定会返回当前条目，冲突的决定返回 409。 |
| POST `/api/simulate` | JSON `SimulationRequest`，包含周一 `week_start` 及 `additions`。每项给出周课内、课外分钟数和认知负荷，可附学分及持续周数。 | 200 `WhatIfSimulationResult`。试算读取当前课表，对正式日程零写入。滑块预览附 `?include_advice=false`，只运行本机计算。默认值 true 保留原有建议接口。 |
| POST `/api/agent/confirm/{task_id}` | 路径是审批卡 ID，与日程任务 ID 独立。JSON `ApprovalDecision` 含 `run_id, revision, decision`，决定为 `confirm` 或 `cancel`。 | 200 `ApprovalReceipt`，含相同 ID、版本和决定。同一决定重试返回原回执。确认才允许执行对应 Diff，取消时不执行。 |

业务失败使用 `{"error":{"code":"...","message":"..."}}`。请求校验失败为 422，未知 ID 为 404。决定冲突或预览后本地数据发生变化为 409，失效审批为 410。上传支持 TXT、PDF、DOCX、XLSX、PNG、JPEG，单文件上限 20 MiB，过大或格式不支持分别为 413 / 415。每次投喂最多选择 8 份文件。

### 深理工教务同步接口

| 入口 | 用途 |
| --- | --- |
| GET `/api/schools/suat/extension.zip` | 交付带版本号的本机扩展 ZIP；工作台安装向导区分新版版本标记和旧版实际握手。 |
| POST `/api/schools/suat/timetable/auto` | 主入口。正文如 `{"resources":["timetable","exams","grades"]}`。未指定时只处理课表，收到 202 后查询进度。学校负责登录，扩展仅向本机发送所勾选的表格字段。 |
| POST `/api/schools/suat/timetable` | 保留手工指定学期的流程，提交第一周周一 `start`、`weeks` 和可选 `periods`。 |
| GET `/api/schools/suat/timetable` | 返回 `job` 和 `last_term`。可查看扩展连接、需要补学期或节次、待复核、成功、取消或失败，以及每种数据的读取/更新数。 |
| POST `/api/schools/suat/timetable/{id}/times` | 补充学期范围或节次时钟，处理当前已读课表。 |
| POST `/api/schools/suat/timetable/{id}/confirm?revision={changes.revision}` 或 `.../{id}/cancel` | 核对变更或取消；过期预览需重新确认。 |
| POST `/api/schools/suat/timetable/file`、`.../academic-file` | 从本机 HTML/粘贴表格提取后，分别提交 CSV 课表及其第一周日期，或考试/成绩的结构化行。HTML 不进入 API。 |
| GET `/api/schools/suat/records` | 查看本机的考试明细与各学期成绩。手工日程独立于按学校和学期管理的课表；未读到的考试、成绩保留上次记录。 |

规则和文件校验、组会及赶路计算通过 `/api/campus/*` 调用。生活记录使用 `GET/POST /api/life`，写入包含幂等编号与强类型操作。从 Chat 写入相同数据需复核。模型配置使用 `GET/PUT /api/model-settings`，`POST .../catalog` 向所选平台读取模型列表，`POST .../reset` 恢复启动设置；密钥仅用于当前本机进程，GET 不返回密钥。完整接口可在运行中查看 `/docs`。

## SSE

前端用 `fetch` 发起 **POST `/api/agent/stream`**，发送 `Accept: text/event-stream` 与 JSON `AgentRequest`。其中 `request_id` 是客户端生成的幂等键。每次提交选择一种输入。

- 投喂栏发送 `text`、`file_ids` 中的一项或两项，由模型路由。
- 对话面板发送 `session_id` 和 1–16,000 字符的 `text`，可附 `file_ids`、当前 `workspace_view` 和选中的 `view_week`。同会话已有一轮执行时，新的并行请求返回 409。重连复用原 `request_id`。
- 推演面板点击「听取取舍建议」会发送完整的 `simulation: SimulationRequest`，按滑块选值计算并流式返回建议。
- 日程中的重排按钮发送 `action: "reschedule_overdue_tasks"`，直接检查逾期任务。重排涉及写入时，仍须确认。
- 周历的「评估课程负荷」发送 `action: "assess_course_load"` 与所选周一 `view_week`。聊天也可调用同一个工具。Agent 汇总本周待评估的教务课程，把课程名、学分、本周上课分钟数及已填的专业、年级交给当前强模型。审批卡列出每门课的建议和理由。确认后按学期内的课程 ID 保存，教务刷新和调课后继续复用。手工录入的课程保留本人设置的负荷。
- 如果日历提示「当前后端版本不支持课程负荷评估」，请停止原开发启动器，重新运行 `bash scripts/dev.sh`，再点「重新读取课表」。Vite 会即时更新前端，正在运行的 Python 进程仍使用启动时的接口。评估期间可在周历重新打开进度或审批卡。整周完成后，周历会显示已评估的课程数。
- `GET /api/schedule` 的每个小节保留原始起止时间。`blocks[].cognitive_load` 为排程实际使用的值，`course_load_reasons` 按课程 ID 返回已确认的评估依据。未评估的教务课程在界面标为「负荷待评估」，计算时沿用导入默认值。周历仅在显示时合并同课同地同教师、课间不超过十分钟的相邻节次，点开可查看逐节明细。

服务为同一请求分配稳定的 `run_id`。相同键配不同内容返回 409。建立流后发送 UTF-8 的 `text/event-stream`，禁用缓存。以下是一个以空行结束的计划事件。

```text
id: 1
data: {"type":"plan","payload":{"run_id":"f807a278-5853-407a-8c16-21ab1b193c43","steps":["核对报名条件","准备审批草稿"]}}

```

JSON 信封固定为 `type` 与 `payload`，每个 payload 带 `run_id`。同一运行的 SSE `id` 从 1 递增。断线时用原请求及 `Last-Event-ID` 重连，服务重放游标之后的事件；无法重放时返回 410（`stream_expired`）。前端按运行与事件 ID 去重。原生 GET EventSource 不适用这个 POST 契约。

| type | payload 中的其余字段 | UI 含义 |
| --- | --- | --- |
| plan | `steps: string[]` | 展示可对用户公开的行动计划。 |
| tool_start | `call_id, tool` | 展示开始执行的工具。 |
| tool_result | `call_id, ok, summary` | 对应开始事件，提供脱敏摘要。 |
| hitl_required | `task_id, revision, summary, diff` | 流可保持连接，运行挂起等待决定。`diff` 每项含 `field, before, after`。 |
| token | `text` | 追加面向用户的可见回答。 |
| memory_suggestion | `memory`，含条目 ID、`session_id, request_id, kind, title, evidence, status` 和可选时段 | 展示原话与具体规则。记忆卡独立于业务写入审批，可在聊天结束后决定。 |
| done | `status: completed 或 cancelled`，可选 `result` | 终止运行，关闭流。完成时结果可携带 `kind=export, export_id`、`kind=missing, items` 或 `kind=simulation, request, report`，分别显示下载、缺件和量化对照。 |
| error | `code, message` | 已建立流后的终止错误，随后关闭流。 |

一次运行有一个终止事件。执行轨迹展示公开的计划、步骤、摘要和获批事项。审批卡的 `permission` 为 `WRITE_CRITICAL`。确认回执表示决定已收到，最终执行结果以终止事件为准。本机服务在同一进程保留最多 128 个运行、每个运行最近 256 个事件；等待审批默认 10 分钟。断开浏览器连接时执行仍可等待。重启后历史决定可以重读，未决审批失效，旧执行流返回 410。使用单个 Uvicorn worker。

例如审批事件给出 `task_id=5a872715-33ae-49e5-9e16-1cb858c69dc6` 和版本 1。学生点确认后，客户端向 `/api/agent/confirm/5a872715-33ae-49e5-9e16-1cb858c69dc6` 提交以下 JSON。点击取消则将 `decision` 设为 `cancel`。

```json
{"run_id":"f807a278-5853-407a-8c16-21ab1b193c43","revision":1,"decision":"confirm"}
```

## 引擎行为

- **通知。** 先 PUT 个人画像，再提交文字或文件。无关通知归档；相关通知的引文与截止核验通过后，展示办理建议与正式 DDL 的差异。只有确认后才加入日程。原文缺少明确截止时先记录通知。
- **日程。** 北京时间未来七天，工作窗口 08:00–22:00。课程、考试和其他已排任务占用时段。重叠部分按最高负荷计一次。考试或高负荷课后预留 30 分钟恢复。长任务可以分块，微启动时间包含在总量内。逾期重排优先选择精力较宽裕的日子；没排进的任务给出原因，原截止和已完成状态保留。
- **资产和填表。** 上传后把 `file_id` 交给 Agent。证明提取的字段需能在文件文字或转写中找到，确认后增量保存。填表每次选择一个 Word 或 Excel 模板，可附文字或 PDF 要求。支持 `{{字段}}`、Word 表格空格和 Excel 表头下的空单元格。模型选择位置、资产和字段，本地读取字段值、检查缺件、生成文件名。确认 Diff 后导出填好的原格式模板、重命名附件及合并 PDF；合并上限 300 页，附件合计上限 64 MiB。
- **负载试算。** 基线读取本周课表、学分、已排时间与常规待办。归并重叠时间，以分钟计算并返回假设（包括每天 8 小时睡眠、2 小时生活开销，基础课程每学分估算每周 60 分钟课外投入）。新增项使用输入的周学时，按五个工作日均分。强模型只生成建议；建议服务不可用时仍返回数字，`advice` 为 null。

### 对话历史与偏好

强模型在同一次对话运行中可以直接查询日程与资产、试算负载或发起排程。上传证明后也能在对话中确认入库。写入及导出工具复用现有审批，执行记录展示公开步骤和工具状态。程序把每个会话最近最多 16 轮完整交流作为模型历史，两侧文本各取至多 6,000 字，合计限 24,000 字。SQLite 保留完整的聊天记录。重启后，已结束的轮次可继续引用，意外中断的轮次标为中断。

每轮正常回复后，快模型从用户本轮原话提取候选。引用须能在原文找到。`fact` 记录个人事实，`preference` 记录一般偏好，`unavailable` 提议按周预留时段。周一至周日用 1–7 表示，起止用北京时间零点后的分钟数，结束小于开始表示跨午夜。含糊的「晚上」会在卡片上显示具体建议时间供核对。只有记住后才会进入跨会话上下文和排程；撤销会删除生效规则，原始聊天保留。提取失败仍可读回已经生成的回复。

日程查询、普通排程和逾期重排使用相同的固定时段。已有课程重叠时会显示冲突。负载推演按未来一周的规则扣除可学习时段内的占用，重叠只计一次。事实和一般偏好可以作为模型上下文，只有带具体时段的规则会占用日历。

### 模型与测试

在启动后端的环境中设置 `FAST_MODEL`、`STRONG_MODEL` 为 Pydantic AI 供应商模型标识，并配置对应供应商凭据。快模型负责路由、转写和信息提取；强模型负责任务拆解、字段映射和取舍建议。未单设强模型时复用快模型。上传至本地与把所选资料交给模型是两步。每个专项的指令固定，个人资料和工具结果作为当次输入。超过 2,000 字符的资料保存在本次运行目录，模型取得预览、长度与引用，可按每段 1,600 字符读取。

在仓库根目录用后端环境运行 `python -m pytest backend/tests`。测试全程禁止向真实模型发请求，使用 Pydantic AI 的 TestModel 和 FunctionModel。真实 HTTP 测试会临时监听回环端口，验证浏览器断线期间的审批和重放。

## 本地验收

从仓库根目录执行以下命令。需要 Python 3.10+ 以及 Node 20.19+（20.x）或 22.12+。

```bash
python -m venv backend/.venv
backend/.venv/bin/python -m pip install -e './backend[dev]'
npm --prefix frontend ci
bash scripts/dev.sh
```

Windows 上将安装命令的解释器换为 `backend/.venv/Scripts/python.exe`，用 Git Bash 运行启动脚本，也可用该解释器直接运行 `scripts/dev.py`。打开 `http://127.0.0.1:5173`，确认显示「后端已连接」，开发者工具可看到对 8000 端口的请求。Ctrl+C 停止两个服务。运行后端测试用该解释器执行 `-m pytest backend/tests`，构建前端用 `npm --prefix frontend run build`。

双服务运行期间，可用装有 Playwright 的项目解释器运行 `python scripts/check_web_health.py`。Windows 已安装 Edge 时可加 `--channel msedge`。这会验证浏览器实际读到的响应、CORS 响应头、断线提示和手动重试。

### 工作台浏览器验收

在仓库根目录，使用后端虚拟环境安装 `python -m pip install -e "./backend[dev,browser]"`，并执行 `npm --prefix frontend ci`。安装 Playwright Chromium（`python -m playwright install chromium`），或在 PowerShell 指定已安装的 Edge（`$env:UNILIFE_BROWSER_CHANNEL='msedge'`）。测试在独立的回环端口启动服务，运行 `python -m pytest frontend/tests`。用例自行启动 Vite 和独立数据目录下的 FastAPI，以 Pydantic AI FunctionModel 代替外部模型，对浏览器、HTTP、文件和数据库进行端到端验收。

浏览器会保存个人资料，分别取消和确认通知，刷新后接回审批，上传 Word、Excel 和证明 PDF，下载并重新打开 ZIP 中的文件，也会录入一门课程再比较新增负载。可附 `--basetemp=tmp/stage3-browser` 将各流程截图放在指定的独立测试目录。工作台用会话存储暂存未完成的请求，连接中断后从事件编号续读，刷新标签页时从同一请求重放；终止事件会清除暂存请求。

### 构建和验收桌面后端

在仓库根目录用后端虚拟环境构建。以下命令适用于 Windows PowerShell。

```powershell
backend/.venv/Scripts/python -m pip install -e "./backend[sidecar,dev]"
backend/.venv/Scripts/python backend/build_sidecar.py
backend/.venv/Scripts/python -m pytest -s backend/packaging_tests
```

将生成的 `backend/dist/unilife-backend.exe` 复制到目标 Windows 机器即可启动本地 API。选一个空闲端口和一个用于保存个人数据的目录，例如：

```powershell
$env:UNILIFE_PORT = '18765'
$env:UNILIFE_DATA_DIR = Join-Path $env:LOCALAPPDATA 'UniLife OS\我的工作台'
& './backend/dist/unilife-backend.exe'
```

在另一窗口运行 `Invoke-RestMethod http://127.0.0.1:18765/api/health` 检查服务。桌面宿主启动子进程时传入同一个端口和数据目录，使用回环地址访问 API。首次写入会创建目录与 SQLite 文件。独立包沿用源码的模型配置。单文件包的依赖会在启动时临时解包，用户资料保存在配置的数据目录。[PyInstaller 运行时说明](https://pyinstaller.org/en/stable/runtime-information.html)

打包验收会单独复制成品，从空工作目录启动，核对健康响应、SQLite 资料、上传文件字节、SSE 和试算。本机模拟 OpenAI 兼容服务提供流式回复和结构化记忆候选。测试确认记忆后重启 exe，读回原会话、回复和记忆决定，再切换新数据目录验证隔离。构建输出和工作文件位于 `backend/dist/`、`backend/build/`。

<a id="tauri-desktop"></a>

### Tauri 桌面应用

先安装当前系统所需的 Rust 工具链和原生依赖。在仓库根目录激活后端虚拟环境，然后执行下面的命令。PyInstaller 会保留独立后端，并按本机平台和架构将一份副本写入 `src-tauri/binaries/`。修改 Python 后端后，重新运行构建脚本即可更新这份副本。[各系统的 Tauri 环境要求](https://v2.tauri.app/start/prerequisites/) · [Sidecar 命名约定](https://v2.tauri.app/develop/sidecar/)

```bash
python -m pip install -e './backend[sidecar,dev,browser]'
npm --prefix frontend ci
python backend/build_sidecar.py
npm --prefix frontend run desktop -- dev
```

桌面开发窗口使用 1420 端口的 Vite 服务。安装版直接加载内置的 `frontend/dist`。两者都由 Rust 选择回环端口，将系统的 `app_data_dir` 传给本次启动的后端。后端在就绪后通过专用管道报告实际地址，React 用它访问 REST、SSE 和文件下载。关闭主窗口时，宿主先请求后端正常退出，超时再终止整组进程。Windows 下应用进程被强制结束时，系统也会清理同组的后端进程。

运行 `npm --prefix frontend run desktop -- build` 生成安装包，产物在 `src-tauri/target/release/bundle/`。运行 `python -m pytest backend/packaging_tests` 检查冻结后端、端口竞争和退出。Windows 可先执行 `npm --prefix frontend run desktop -- build --debug --no-bundle`，再执行 `python -m pytest -s backend/desktop_tests`，检查 WebView2 实际请求、正常关窗和宿主被终止后的进程清理。

推送形如 `v0.1.0` 的版本标签，或在 Actions 的 **Desktop release** 中输入版本标签手动运行。三个构建任务从同一提交分别生成 Windows NSIS、macOS DMG、Linux DEB 和 AppImage，上传到同一份草稿，供维护者检查后发布。每份安装包包含对应运行器架构的后端。[发版工作流](../.github/workflows/release.yml)
