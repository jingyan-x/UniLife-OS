# UniLife 本地工作台 HTTP 契约 v1

React 通过 HTTP 访问本机 FastAPI。开发前端为 `http://127.0.0.1:5173`，API 为 `http://127.0.0.1:8000`。健康检查走真实跨源请求。开发服务允许端口 5173 上的 `127.0.0.1` 和 `localhost` 两个浏览器来源，监听回环地址。生产打包时另行确定桌面端来源。

**Stage 1 可调用 `GET /api/health`。** 本文其余路径为后续实现契约，当前调用返回 404。运行中服务的 `/docs` 和 `/openapi.json` 只列已开放的路由。[Pydantic 模型](../backend/app/models/contracts.py) 是字段、枚举和约束的机器可读定义，可用 `model_json_schema()` 查看。所有业务 ID 使用 UUID，日期用 ISO 8601，时刻必须带 UTC 偏移。校园日界线使用北京时间。

## 领域模型

| 模型 | 字段与含义 |
| --- | --- |
| StudentProfile | `id, grade, college, major, goals, daily_energy_budget`。可选 `political_affiliation` 由学生主动填写，用于核对通知适用条件。精力预算以加权分钟计。 |
| AssetItem | `id, file_id, title, kind, fields, created_at`。领域记录和原始上传文件各有自己的 ID。`fields` 存证书、成绩单、经历或证明上的字段。 |
| EnergyTask | `id, title, deadline, estimated_minutes, cognitive_load, micro_starter, depends_on`。负荷取 `low / medium / high`，预算权重分别为 1、2、3。启动动作含 `action, minutes`，最长 15 分钟，计入任务总耗时。依赖引用其他任务 ID。 |
| NoticeIntel | `id, title, is_relevant, relevance_reason, deadline, prerequisites`。每个前置步骤含动作、通知原文依据和建议提前天数。相关通知可提出至多 3 步；无相关性时步骤为空。公告没写清截止时刻时保留空值，建议时间不会冒充校方 DDL。 |
| WhatIfSimulationResult | `week_start, baseline, scenario, delta, assumptions, advice`。前后两组指标包含每周可用自习小时、高负荷天数、每周睡眠及休息余量小时。差值为假设情景减基线。`advice` 可为空，数值由确定性工具产生。 |

后端拥有 SQLite 和本地文件。前端只传 ID，不持有后端路径。后续资产文件的增量写入、依赖图检查、调度计算和外部模型调用均由 Stage 2 实现。

### 工作区边界

| 目录 | 负责的内容 |
| --- | --- |
| `backend/app/core`、`models` | 服务配置、跨接口共用的 Pydantic v2 数据模型。 |
| `backend/app/agents`、`tools`、`storage` | 后续分别承载 Pydantic AI 运行上下文、确定性工具、本机 SQLite 和文件操作。 |
| `frontend/src/api`、`types` | HTTP 客户端与前端使用的响应类型。 |
| `frontend/src/pages`、`components` | React 页面与可交互组件。 |

现有 Streamlit 应用仍从仓库根目录的 `app.py` 启动。新后端从 `backend/` 加载 `app.main:app`，两者各自使用独立的 Python 环境。

## REST

| 方法与路径 | 请求 | 成功响应 |
| --- | --- | --- |
| GET `/api/health` | 无 | 200 `{"status":"ok","service":"unilife","api_version":"1"}`。进程存活，调用无需模型密钥。 |
| POST `/api/upload` | `multipart/form-data`，单个二进制字段 `file`。原始截图、PDF、证书和模板均通过此入口进入。 | 201 `UploadReceipt`，含 `file_id, filename, media_type, size_bytes`。上传与确认导出是两个动作。 |
| GET `/api/assets` | 可选 `cursor` 和 `limit`（1–100，默认 50）。 | 200 `AssetPage`，`items` 和 `next_cursor`，末页游标为 null。 |
| GET `/api/schedule` | 必填 `start, end` 日期，例如 `?start=2026-12-07&end=2026-12-14`。从起始日零点至结束日零点，包含前者。 | 200 `ScheduleView`，含 `tasks` 及与范围相交的 `blocks`。块的起止时刻用半开区间，类型区分课程、考试、任务与缓冲。 |
| POST `/api/simulate` | JSON `SimulationRequest`，包含周一 `week_start` 及 `additions`。每项给出周课内、课外分钟数和认知负荷，可附学分及持续周数。 | 200 `WhatIfSimulationResult`。试算读取当前课表，对正式日程零写入。 |
| POST `/api/agent/confirm/{task_id}` | 路径是审批卡 ID，与日程任务 ID 独立。JSON `ApprovalDecision` 含 `run_id, revision, decision`，决定为 `confirm` 或 `cancel`。 | 200 `ApprovalReceipt`，含相同 ID、版本和决定。同一决定重试返回原回执。确认才允许执行对应 Diff，取消时不执行。 |

后续业务失败使用 `{"error":{"code":"...","message":"..."}}`。请求校验失败为 422（`invalid_request`），未知 ID 为 404（`not_found`），审批版本过期或同一卡收到相反决定为 409（`approval_conflict`），已失效的审批为 410（`approval_expired`），上传过大或格式不支持分别为 413 / 415。具体文件限制随 Stage 2 的解析器一并发布。

## SSE

前端用 `fetch` 发起 **POST `/api/agent/stream`**，发送 `Accept: text/event-stream` 与 JSON `AgentRequest`。其中 `request_id` 是客户端生成的幂等键，`text` 与 `file_ids` 至少提供一项。服务为同一请求分配稳定的 `run_id`。相同键配不同内容返回 409。建立流后发送 UTF-8 的 `text/event-stream`，禁用缓存。以下是一个以空行结束的计划事件。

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
| done | `status: completed 或 cancelled` | 终止运行，关闭流。 |
| error | `code, message` | 已建立流后的终止错误，随后关闭流。 |

一次运行恰好一个终止事件。推送范围是行动计划、工具结果和最终答复；内部推理、密钥、原始证件和文件内容不放入执行流。Stage 2 验证审批挂起和恢复，Stage 3 实现审批抽屉和工作台。

例如审批事件给出 `task_id=5a872715-33ae-49e5-9e16-1cb858c69dc6` 和版本 1。学生点确认后，客户端向 `/api/agent/confirm/5a872715-33ae-49e5-9e16-1cb858c69dc6` 提交以下 JSON。点击取消则将 `decision` 设为 `cancel`。

```json
{"run_id":"f807a278-5853-407a-8c16-21ab1b193c43","revision":1,"decision":"confirm"}
```

## 本地验收

从仓库根目录执行以下命令。需要 Python 3.10+ 以及 Node 20.19+（20.x）或 22.12+。

```bash
python -m venv backend/.venv
backend/.venv/bin/python -m pip install -e './backend[dev]'
npm --prefix frontend ci
bash scripts/dev.sh
```

Windows 上将安装命令的解释器换为 `backend/.venv/Scripts/python.exe`，用 Git Bash 运行启动脚本，也可用该解释器直接运行 `scripts/dev.py`。打开 `http://127.0.0.1:5173`，确认显示「后端已连接」，开发者工具可看到对 8000 端口的请求。Ctrl+C 停止两个服务。运行后端测试用该解释器执行 `-m pytest backend/tests`，构建前端用 `npm --prefix frontend run build`。Pydantic AI 声明在后端的 `agent` 依赖组，Stage 2 开发时安装 `./backend[dev,agent]`。

双服务运行期间，可用装有 Playwright 的项目解释器运行 `python scripts/check_web_health.py`。Windows 已安装 Edge 时可加 `--channel msedge`。这会验证浏览器实际读到的响应、CORS 响应头、断线提示和手动重试。
