# UniLife OS 接手记录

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

## 下次从这里开始

1. 读这份记录、`git log -5` 和 [路线图](features_roadmap.json)，先运行 `python scripts/verify_baseline.py`，区分既有跳过与新增回归。
2. 从 `P1-02` 开始，先验收按任务、状态和附件披露工具的行为。以 [`agent/schemas.py`](agent/schemas.py) 的注册表为唯一工具来源，对照 [`ui/chat.py`](ui/chat.py) 和 [`agent/planning_tasks.py`](agent/planning_tasks.py) 的现有入口。保留明确的任务选择和已验证的确认流程。
3. 只处理这一项。单项与基线验收通过后，在路线图标记通过，在此记录改动、测试结果和下一项，再单独提交。 [Anthropic 长时程工程方法](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents)
