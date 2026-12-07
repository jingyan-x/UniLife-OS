<p align="center">简体中文 | <a href="README_EN.md">English</a></p>

<h1 align="center">UniLife-OS</h1>
<p align="center"><strong>告诉它「周三晚上要训练」，点一下「记住」，下次排计划时那晚就给你留着。</strong></p>
<p align="center">
<img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-586954?style=flat">
<img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.115%2B-586954?style=flat">
<img alt="Pydantic AI" src="https://img.shields.io/badge/Pydantic%20AI-1.x-586954?style=flat">
<img alt="React 18" src="https://img.shields.io/badge/React-18-586954?style=flat">
<img alt="Tauri 2.0" src="https://img.shields.io/badge/Tauri-2.0-586954?style=flat">
<a href="LICENSE"><img alt="Apache License 2.0" src="https://img.shields.io/badge/License-Apache%202.0-832e30?style=flat"></a>
</p>
<p align="center"><a href="docs/assets/hero-workbench.png"><img src="docs/assets/hero-workbench.png" width="900" alt="UniLife 校园工作台，主区试算新增课程，右侧对话保留训练偏好"></a></p>
<p align="center">平时可以随手聊，需要办事时，助手能查课表、改日程、填文件，并把执行回执留在原会话。</p>

<p align="center"><a href="https://github.com/jingyan-x/UniLife-OS/releases/download/v0.1.0/unilife-os-promo.mp4"><strong>观看 76 秒有声完整版（MP4）</strong></a></p>

<details>
<summary>看 12 秒 GIF · 从聊天到日程</summary>
<p align="center"><img src="docs/assets/demo.gif" width="960" alt="在聊天中确认每周训练偏好，周三晚的日程随即预留时间"></p>
</details>

<sub>完整版配乐为 Kevin MacLeod 的《Carefree》（剪辑版，含淡入淡出及新增音效）。<a href="https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1400037">曲目</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a></sub>

## 一条通知，三种做法

报名截止写在群里，课表在教务，证明在文件夹，最容易漏的是提交前还要去学院盖章。

| 传统校园软件 | 普通 AI 聊天框 | UniLife-OS · True Agent OS |
| --- | --- | --- |
| 进教务查课，再去待办里找时间 | 解释通知，列出建议日期 | 核对通知依据，把盖章和提交按依赖关系写入待办 |
| 下次填表时再去找附件 | 起草答案，由你逐格粘贴 | 从本机材料匹配字段，预览后导出成品 |

## 工作台能替你办什么

<table>
<tr>
<td width="38%"><strong>把教务课表带进来</strong><br><br>教室一换就要改日历，深圳理工大学（SUAT）的学生装好扩展并用默认浏览器登录教务后，点「导入教务信息」即可同步所选课表、考试和成绩摘录，重复刷新会识别已有时段。</td>
<td width="62%"><a href="docs/assets/onboarding-suat.png"><img src="docs/assets/onboarding-suat.png" alt="模型平台与空白密钥栏；SUAT 教务同步和首次安装扩展引导"></a></td>
</tr>
<tr>
<td width="38%"><strong>让日程记住周三晚上</strong><br><br>「我周三晚上要训练」容易淹没在聊天记录里，助手把它提成一张记忆卡，你点「记住」，周历就会预留这段时间，后续排程会避开它。</td>
<td width="62%"><a href="docs/assets/chat-memory-sync.png"><img src="docs/assets/chat-memory-sync.png" alt="聊天中的训练偏好候选与确认后周三晚的固定安排"></a></td>
</tr>
<tr>
<td width="38%"><strong>把盖章排在截止之前</strong><br><br>报名通知里一句“提交前需学院盖章”容易漏掉，助手会按个人资料筛选通知，引用原文倒推办理日期，经你确认后把盖章列为提交的前置任务。</td>
<td width="62%"><a href="docs/assets/notice-hitl.png"><img src="docs/assets/notice-hitl.png" alt="创新基金通知中的盖章依据，以及办理日期和提交截止的审批卡"></a></td>
</tr>
<tr>
<td width="38%"><strong>看看这周还接不接得下</strong><br><br>想再选一门课时，先试算它会占多少时间（图中每周自习从 85.5 降到 80.5 小时），遇到逾期待办也能按精力预算预览重排，确认后再改日程。</td>
<td width="62%"><a href="docs/assets/energy-whatif.png"><img src="docs/assets/energy-whatif.png" alt="负载推演结果，自习余量从 85.5 降到 80.5 小时，高负荷天数从 0 变为 4"></a></td>
</tr>
<tr>
<td width="38%"><strong>用自己的材料填表</strong><br><br>又要填同一份经历时，上传证明和 Word 或 Excel 模板，助手核对字段来源与缺件，你确认映射和附件名后，就能下载填好的申报包。</td>
<td width="62%"><a href="docs/assets/assets-form-fill.png"><img src="docs/assets/assets-form-fill.png" alt="志愿证明资产、申请人字段映射和 ZIP 导出前的附件预览"></a></td>
</tr>
</table>

图中均为真实工作台和虚构学生数据，模型回复由本地测试模型提供。并排细节来自对应操作步骤，点图可放大。聊天还可记账、记运动与睡眠、汇总组会回填码，以及检查提交文件的 PDF 页数和可能泄露的姓名、学号。 [聊天任务清单](docs/chat-harness.md)

## 底层怎么工作

**Agent = Model + Harness.** 模型提出做法，工具按真实数据计算，Harness 管理工具权限、审批与回执。

**系统架构**

```mermaid
flowchart TB
    subgraph desktop["Tauri 2 桌面应用"]
        UI["React · TypeScript"]
        subgraph sidecar["PyInstaller Sidecar"]
            API["FastAPI"]
            H["Pydantic AI Harness"]
            S["SchoolAdapter · SUAT"]
        end
    end
    UI <-->|REST / SSE| API
    API --> H
    API --> S
    H <--> DB[("SQLite + 本地文件")]
    S --> DB
    S <--> B["教务门户 · 浏览器扩展"]
    H <--> M["已配置的模型 API"]
    classDef default fill:#fffaf2,stroke:#ad9f8b,color:#302722
    classDef engine fill:#e7eee3,stroke:#66775e,color:#293528
    class H engine
    style desktop fill:#f5f2ec,stroke:#b5aa97,color:#302722
    style sidecar fill:#fffdf9,stroke:#c9c0b0,color:#302722
```

桌面窗口启动时分配本机端口和应用数据目录，关闭时回收后端进程。浏览器开发模式使用同一套 React 与 FastAPI。教务登录态由浏览器处理，本机 SQLite 和文件系统保存会话、课表及材料，无需外部数据库。使用云模型时，本次推理需要的对话或所选资料会发给配置的服务商。

**一项请求怎样变成结果**

```mermaid
flowchart TB
    I["投喂栏 · 通知或文件"] --> F["FAST_MODEL · 意图初筛"]
    F --> T["业务工具 · 计算或拟定改动"]
    C["Chat · 消息与近期上下文"] --> A["STRONG_MODEL · 回复或调工具"]
    A --> T
    A -->|对话结束| E["FAST_MODEL · 记忆提取"]
    T -->|查询或试算| R["返回结果"]
    T -->|待写入改动| G{"HITL · 确认改动？"}
    E -->|记忆卡| G
    G -->|确认 / 记住| W["本机落盘并刷新视图"]
    G -->|取消 / 忽略| X["放弃这项改动"]
    classDef default fill:#fffaf2,stroke:#ad9f8b,color:#302722
    classDef engine fill:#e7eee3,stroke:#66775e,color:#293528
    class F,A,E engine
    style G fill:#f2e2db,stroke:#884343,color:#50292a
```

- **上下文与 KV-Cache。** 稳定指令与动态资料分开，便于模型服务复用相同的提示词前缀。低频操作按需加载参数。超过 2,000 字符的工具输出落盘，模型先读预览，再按需分段读取。
- **计算与写入。** 排程按实际分钟和认知负荷扣减预算，重叠时段取最高负荷计一次。审批带数据版本，预览过期需重新核对。SUAT 通过 `SchoolAdapter` 接入，其他学校可实现同一接口。 [排程实现](backend/app/tools/energy_scheduler_engine.py) · [学校适配器](backend/app/tools/suat_edu/adapter.py)

## 快速开始

**安装桌面版**

版本发布后，在 Releases 的 **Assets** 选择 Windows 的 `.exe`、macOS 的 `.dmg`，或 Linux 的 `.AppImage` / `.deb`。若列表为空，可用下方命令从源码启动。 [GitHub Releases](https://github.com/jingyan-x/UniLife-OS/releases) · [版本说明](RELEASE_NOTES.md)

首次打开「模型设置」，选择平台，输入自己的 API Key 和模型 ID，点「应用模型」。密钥仅保存在本次后端进程的内存中。

- **Windows** 核对安装包来自本项目后，若 SmartScreen 提示“Windows 已保护你的电脑”，可选「更多信息 → 仍要运行」。 [Microsoft](https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation)
- **macOS** 将应用拖入「应用程序」并尝试打开。若遇到未签名提示，核对来源后，在「系统设置 → 隐私与安全性」为该应用选择「仍要打开」。 [Apple](https://support.apple.com/en-us/102445)

**开发者**

在本版本仓库根目录，激活 Python 3.10+ 虚拟环境，准备好 Node.js 22.12+ 和 npm，然后运行三条命令。

```bash
python -m pip install -e "./backend"
npm --prefix frontend ci
python scripts/dev.py
```

打开 [127.0.0.1:5173](http://127.0.0.1:5173)，看到「后端已连接」即可使用。Ctrl+C 停止两个服务。 [配置、测试与桌面打包](docs/API_CONTRACT.md)

<details>
<summary><strong>Roadmap · 后续方向</strong></summary>

- 收集其他高校的脱敏样本，为更多教务系统实现适配器。
- 探索 Android APK，验证移动端的本地存储和后端运行方式。

</details>
