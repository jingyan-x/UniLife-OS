<p align="center"><a href="README.md">简体中文</a> | English</p>

<h1 align="center">UniLife-OS</h1>
<p align="center"><strong>Tell it Wednesday is practice night. Click Remember, and your next study plan leaves the evening free.</strong></p>
<p align="center">
<img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-586954?style=flat">
<img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-0.115%2B-586954?style=flat">
<img alt="Pydantic AI" src="https://img.shields.io/badge/Pydantic%20AI-1.x-586954?style=flat">
<img alt="React 18" src="https://img.shields.io/badge/React-18-586954?style=flat">
<img alt="Tauri 2.0" src="https://img.shields.io/badge/Tauri-2.0-586954?style=flat">
<a href="LICENSE"><img alt="Apache License 2.0" src="https://img.shields.io/badge/License-Apache%202.0-832e30?style=flat"></a>
</p>
<p align="center"><a href="docs/assets/hero-workbench.png"><img src="docs/assets/hero-workbench.png" width="900" alt="UniLife workbench with a course workload scenario and a saved training preference in chat"></a></p>
<p align="center">Chat about your week, or ask the assistant to check a class, reschedule work or fill a form. Execution receipts stay in the conversation.</p>

<p align="center"><a href="https://github.com/jingyan-x/UniLife-OS/releases/download/v0.1.0/unilife-os-promo.mp4"><strong>Watch the full 76-second demo with sound (MP4)</strong></a></p>

<details>
<summary>Watch the 12-second GIF · From chat to calendar</summary>
<p align="center"><img src="docs/assets/demo.gif" width="960" alt="Confirm a weekly training preference in chat and see Wednesday evening reserved in the calendar"></p>
</details>

<sub>Full video music: “Carefree” by Kevin MacLeod (edited excerpt with fades and added sound effects). <a href="https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1400037">Track</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a></sub>

## One notice, three workflows

The deadline is in a group chat, your timetable is in the university portal, and the evidence is in a folder. The easy thing to miss is the stamp you need before submitting.

| Traditional campus software | Standalone AI chat | UniLife-OS · True Agent OS |
| --- | --- | --- |
| Look up classes in one app and find a slot in another | Explain the notice and suggest dates | Check the source and save getting the stamp as a dependency of submission |
| Find the attachments again for the next form | Draft answers for you to paste into each field | Match fields to local records, preview the changes and download the filled form |

## What the workbench can do

<table>
<tr>
<td width="38%"><strong>Bring in your SUAT timetable</strong><br><br>When classes move, students at Shenzhen University of Advanced Technology (SUAT) can use the extension and their usual browser login to sync classes, exams and grade records, with repeat imports reconciled against the saved timetable.</td>
<td width="62%"><a href="docs/assets/onboarding-suat.png"><img src="docs/assets/onboarding-suat.png" alt="Model setup with an empty key field, alongside the SUAT sync and extension setup controls"></a></td>
</tr>
<tr>
<td width="38%"><strong>Keep Wednesday evenings free</strong><br><br>When you say “I train on Wednesday evenings,” the assistant proposes a recurring block that the calendar reserves and the planner works around once you click Remember.</td>
<td width="62%"><a href="docs/assets/chat-memory-sync.png"><img src="docs/assets/chat-memory-sync.png" alt="A training preference in chat and the Wednesday evening block after confirmation"></a></td>
</tr>
<tr>
<td width="38%"><strong>Work back from a deadline</strong><br><br>When a notice says “faculty stamp required,” the agent checks whether it applies to you, cites the requirement and, with your approval, saves getting the stamp as a prerequisite for submission.</td>
<td width="62%"><a href="docs/assets/notice-hitl.png"><img src="docs/assets/notice-hitl.png" alt="The cited stamp requirement and approval for both the prep date and final deadline"></a></td>
</tr>
<tr>
<td width="38%"><strong>See what actually fits</strong><br><br>When another course has to fit, preview its cost in study time (85.5 hours a week falls to 80.5 here), or use your energy budget to reschedule overdue work after review.</td>
<td width="62%"><a href="docs/assets/energy-whatif.png"><img src="docs/assets/energy-whatif.png" alt="Calculated workload change: study time falls from 85.5 to 80.5 hours and high-load days rise from zero to four"></a></td>
</tr>
<tr>
<td width="38%"><strong>Fill a form from your own records</strong><br><br>When another form asks for the same details, the agent matches your evidence to a Word or Excel template, checks for missing documents and generates a ZIP once you approve the mapping and filenames.</td>
<td width="62%"><a href="docs/assets/assets-form-fill.png"><img src="docs/assets/assets-form-fill.png" alt="Volunteer evidence, applicant field mapping and filenames before ZIP export"></a></td>
</tr>
</table>

The screenshots show the real workbench with fictional student records and local test-model responses. Paired views show the relevant steps. Click any image to zoom. Chat can also log expenses, workouts and sleep, tally meeting responses, and check PDFs for page limits and possible name or student-ID exposure. [Chat capability guide (Chinese)](docs/chat-harness.md)

## Under the hood

**Agent = Model + Harness.** The model proposes the action, tools calculate against real records, and the harness handles permissions, approvals and receipts.

**System architecture**

```mermaid
flowchart TB
    subgraph desktop["Tauri 2 desktop"]
        UI["React · TypeScript"]
        subgraph sidecar["PyInstaller sidecar"]
            API["FastAPI"]
            H["Pydantic AI Harness"]
            S["SchoolAdapter · SUAT"]
        end
    end
    UI <-->|REST / SSE| API
    API --> H
    API --> S
    H <--> DB[("SQLite + local files")]
    S --> DB
    S <--> B["School portal · browser extension"]
    H <--> M["Configured model API"]
    classDef default fill:#fffaf2,stroke:#ad9f8b,color:#302722
    classDef engine fill:#e7eee3,stroke:#66775e,color:#293528
    class H engine
    style desktop fill:#f5f2ec,stroke:#b5aa97,color:#302722
    style sidecar fill:#fffdf9,stroke:#c9c0b0,color:#302722
```

The desktop app starts its backend on a loopback port with an OS-specific data directory and stops it when the window closes. Browser development uses the same React and FastAPI code. The browser handles school sign-in. SQLite and local files hold conversations, timetables and documents. When you use a cloud model, the configured provider receives the context or selected material needed for that request.

**From request to result**

```mermaid
flowchart TB
    I["Inbox · notice or file"] --> F["FAST_MODEL · route input"]
    F --> T["Business tools · calculate or propose"]
    C["Chat · message + recent history"] --> A["STRONG_MODEL · respond or call tools"]
    A --> T
    A -->|After the reply| E["FAST_MODEL · suggest memory"]
    T -->|Read or simulate| R["Return result"]
    T -->|Proposed write| G{"HITL · approve changes?"}
    E -->|Memory card| G
    G -->|Confirm / Remember| W["Commit locally + refresh view"]
    G -->|Cancel / Ignore| X["Discard proposal"]
    classDef default fill:#fffaf2,stroke:#ad9f8b,color:#302722
    classDef engine fill:#e7eee3,stroke:#66775e,color:#293528
    class F,A,E engine
    style G fill:#f2e2db,stroke:#884343,color:#50292a
```

- **Context and KV caching.** Stable instructions are separate from changing records so providers can reuse matching prompt prefixes. Less common actions disclose their parameters on demand. Tool output over 2,000 characters goes to disk with a preview and a reference for chunked reads.
- **Calculation and writes.** The scheduler budgets actual minutes weighted by cognitive load, counting overlaps once at the highest load. Approvals carry a data revision so stale previews require another review. SUAT is the built-in implementation of `SchoolAdapter`. Other universities can implement the same interface. [Scheduler](backend/app/tools/energy_scheduler_engine.py) · [School adapter](backend/app/tools/suat_edu/adapter.py)

## Quick start

**Install the desktop app**

When a release is published, open **Assets** and choose the Windows `.exe`, macOS `.dmg`, or Linux `.AppImage` / `.deb`. If no assets are listed yet, run from source below. [GitHub Releases](https://github.com/jingyan-x/UniLife-OS/releases) · [Release notes](RELEASE_NOTES.md)

On first launch, open **模型设置** (Model settings), choose a provider, enter your API key and model ID, then select **应用模型** (Apply). The key lives in backend memory for that run.

- **Windows** For a verified project download, if SmartScreen shows “Windows protected your PC,” select **More info → Run anyway**. [Microsoft](https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation)
- **macOS** Drag the app into Applications and try opening it once. For an unsigned-build warning, verify the source and select **Open Anyway** for that app under **System Settings → Privacy & Security**. [Apple](https://support.apple.com/en-us/102445)

**For developers**

From the root of this checkout, activate a Python 3.10+ virtual environment and have Node.js 22.12+ and npm on your path. Then run these three commands.

```bash
python -m pip install -e "./backend"
npm --prefix frontend ci
python scripts/dev.py
```

Open [127.0.0.1:5173](http://127.0.0.1:5173) and look for **后端已连接** (Backend connected). Press Ctrl+C to stop both services. [Configuration, tests and desktop builds (Chinese)](docs/API_CONTRACT.md)

<details>
<summary><strong>Roadmap · potential next steps</strong></summary>

- Collect anonymized samples and add adapters for more university portals.
- Explore an Android APK and validate on-device storage and backend execution.

</details>
