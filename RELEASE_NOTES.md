# UniLife-OS v0.1.0

## 简体中文

把报名通知贴进工作台，看看哪天得去盖章。告诉助手周三晚上要训练，让下次排程给你留出时间。UniLife-OS 把聊天、课表和个人材料放进同一个本机工作台。

### 版本亮点

- **聊天可以办事。** 从任一视图发起记账、排程、课程负荷更正或材料检查。涉及确认的改动先列出前后值，成功写入的回执随会话保存。聊到固定安排时，可以点「记住」，之后也可以撤销。
- **课表进得来，也跟得上调课。** 深圳理工大学（SUAT）学生可在默认浏览器登录，同步课表、考试和成绩摘录。课程块按实际时长排列，同课短课间可合并显示，点开仍能看逐节时间。
- **让截止日期带上前置任务。** 从通知原文核对盖章、签字等要求，确认后将办理和提交按依赖关系加入待办。精力排程与 What-if 推演使用同一份课表。
- **把证明变成可交的文件。** 复用已保存的字段填写 Word 或 Excel 模板，检查缺件，核对字段来源与附件名后导出 ZIP。提交前也可检查 PDF 页数和潜在身份信息。

### 下载安装

从本页 **Assets** 选择适合系统和架构的文件。Windows x64 安装包已在本机构建并验证启动与退出。macOS 和 Linux 对应产物由各自的 GitHub Actions 运行器生成，以本页实际附件为准。[版本列表](https://github.com/jingyan-x/UniLife-OS/releases)

| 系统 | 安装包 | 首次运行 |
| --- | --- | --- |
| Windows | `.exe`（NSIS） | 核对来源后运行安装程序。若 SmartScreen 提示，可选「更多信息 → 仍要运行」。[Microsoft 说明](https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation) |
| macOS | `.dmg` | 将应用拖到「应用程序」并打开一次。可信的未签名版本若被拦截，在「系统设置 → 隐私与安全性」为该应用选「仍要打开」。[Apple 说明](https://support.apple.com/en-us/102445) |
| Linux | `.AppImage` 或 `.deb` | 为 AppImage 添加可执行权限后运行，或用系统软件安装器打开 DEB。 |

进入「模型设置」，选择服务商，填入个人 API Key 和模型 ID 后点「应用模型」。教务导入的首次使用者还需按页面指引安装浏览器扩展，或选择本地文件导入。

### 已知限制与反馈

- 内置学校适配器目前覆盖 SUAT。登录和验证码由本人完成。课程类别缺失时，按类别更正负荷需要补充课程名或重新导入带类别的数据。
- 模型密钥保存在后端内存，重启后需重新应用。选择云模型时，本次任务所需的上下文或所选资料会发送给该服务商。
- 已保存的聊天和写入结果可在重启后读回。待审批任务在后端重启后需重新发起。

遇到问题，请附操作系统、版本、复现步骤和脱敏后的报错。项目采用 Apache License 2.0。[反馈问题](https://github.com/jingyan-x/UniLife-OS/issues) · [许可文本](https://www.apache.org/licenses/LICENSE-2.0)

---

## English

Paste a campus notice to find out when to get a faculty stamp. Tell the assistant about Wednesday practice so the next study plan leaves that evening free. UniLife-OS brings chat, your timetable and your documents into one local workbench.

### Highlights

- **Act from chat.** Log an expense, schedule work, correct course loads or check a submission from any view. Review proposed changes before committing them and find the receipts in the conversation. Save or undo a recurring commitment with the memory card.
- **A timetable that keeps up with changes.** SUAT students can sign in through their usual browser to sync classes, exams and grade records. Blocks use actual durations. Consecutive lessons can share a block while keeping each period’s times available.
- **Deadlines with prerequisites.** The agent checks the source for required stamps and signatures. On approval, it saves the preparation and submission tasks with their dependencies. Energy-aware scheduling and what-if scenarios both use your timetable.
- **Paperwork you can submit.** Fill Word or Excel templates from your saved records, spot missing evidence, and preview field sources and attachment names before exporting a ZIP. Submission checks can flag PDF page limits and possible identity disclosures.

### Download and install

Choose an attachment for your OS and architecture under **Assets** on this release. The Windows x64 installer has been built locally and the app tested for startup and shutdown. Native GitHub Actions runners build the macOS and Linux packages. Check the assets attached to this release for availability. [All releases](https://github.com/jingyan-x/UniLife-OS/releases)

| OS | Package | First run |
| --- | --- | --- |
| Windows | `.exe` (NSIS) | Verify the download and run the installer. If SmartScreen prompts, select **More info → Run anyway**. [Microsoft guidance](https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation) |
| macOS | `.dmg` | Drag the app into Applications and open it once. For a trusted unsigned build, choose **Open Anyway** for that app in **System Settings → Privacy & Security**. [Apple guidance](https://support.apple.com/en-us/102445) |
| Linux | `.AppImage` or `.deb` | Give the AppImage executable permission and run it, or open the DEB with your system’s package installer. |

Open **模型设置** (Model settings), choose a provider, enter your API key and model ID, then click **应用模型** (Apply). To import SUAT records for the first time, follow the browser-extension guide or use the local file import.

### Known limitations and feedback

- SUAT is the current built-in school adapter. Complete sign-in and any CAPTCHA yourself. If course categories are missing, name the courses to change or reimport a timetable that includes categories.
- Model keys live in backend memory and must be reapplied after a restart. When you select a cloud model, it receives the context or selected material needed for the task.
- Saved conversations and receipts survive restarts. Submit a pending approval again if the backend restarts.

When reporting a problem, include your OS, version, reproduction steps and a redacted error message. UniLife-OS is licensed under Apache License 2.0. [Report an issue](https://github.com/jingyan-x/UniLife-OS/issues) · [License text](https://www.apache.org/licenses/LICENSE-2.0)
