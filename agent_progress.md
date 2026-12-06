# UniLife OS 接手记录

## 2026-12-06 · Phase 0 完成

- 从干净的 `main` 开始，审计基线 `e0eb59c37468f9a1ffac370521a52bd9ee8c5fd8`。127 个跟踪路径按执行、业务与 UI、文档与测试分工通读或验证格式。在审计报告中保留逐文件范围、缺陷账本及验证边界。 [审计报告](docs/AUDIT_REPORT.md)
- 初始化 24 个 Feature，包含当前阶段、依赖、测试步骤和布尔验收结果。每项初始为 `passes: false`。Phase 0 是工程初始化，应用实现与 Phase 1 尚未改动。 [路线图](features_roadmap.json)
- 增加 `python scripts/verify_baseline.py`。默认先用隔离数据启动五个工作台页签，再跑全量 pytest。`--serve` 从本机启动应用，`--serve --demo` 使用现有演示模式。 [启动与基线入口](scripts/verify_baseline.py)
- 最终基线在 Windows / Python 3.12.14 上通过五页冒烟，pytest 收集 139 项，138 项通过，1 项跳过。跳过项使用解包的教务扩展，需要 Playwright Chromium。Edge 上的模拟教务登录、回环桥接与 Stub 模型协议测试通过。另实测 Streamlit 健康端点为 `200 ok`，三项 PWA 静态资源返回 200。
- 优先开放项为工具注册分裂、通用写入缺统一确认、个人模式混入样例数据。实际教务账号、商业模型、Tavily、视觉接口与 PWA 离线安装留待授权环境实测。 [缺陷账本](docs/AUDIT_REPORT.md#缺陷与后续账本)

## 下次从这里开始

1. 读这份记录、`git log -5` 和 [路线图](features_roadmap.json)，先运行 `python scripts/verify_baseline.py`，区分既有跳过与新增回归。
2. 本轮汇报后，从 `P1-01` 开始，先写通用与专项工具注册、嵌套 Schema 校验和 MCP descriptor 投影的验收测试。读取 [`agent/__init__.py`](agent/__init__.py)、[`agent/harness.py`](agent/harness.py)、[`agent/planning_tasks.py`](agent/planning_tasks.py)、[`agent/submission_task.py`](agent/submission_task.py) 和 [`agent/opportunity_tools.py`](agent/opportunity_tools.py)。保留专用入口已有的确认和业务行为。
3. 只处理这一项。单项与基线验收通过后，把该项改为 `passes: true`，在此记录改动、测试结果和下一项，再形成原子化提交。 [Anthropic 长时程工程方法](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents)
