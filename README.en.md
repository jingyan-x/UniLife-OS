# UniLife OS

[简体中文](README.md) · [See it in action](#see-it-in-action) · [What you can do](#what-you-can-do) · [Agent architecture](#how-the-agent-works) · [Key algorithms](#a-few-algorithms-worth-a-look) · [Run it locally](#run-it-locally)

> “The competition closes Friday, but my department needs the materials by Wednesday. Can I fit that in around my labs?”

UniLife OS is the campus agent we built to run on your own computer. Give it the notice and it can find the first step you need to take, check your timetable, and put together a plan you can approve. The same workspace is where you can find your classroom, track spending, get a group together, or plan a workout.

## See it in action

### Can I fit this in?

Bring the notice and an estimate of how long you need to prepare. UniLife pulls out the department review and the final submission date, shows where each came from, and finds a continuous block around your classes, confirmed meetings, and workouts. Confirm once to save the preparation block and the deadline to-dos together.

![A planning preview with a preparation block, department review, final deadline, and confirmation button](docs/screenshots/opportunity-plan-demo.webp)

*The app calculated this plan from a sample notice and timetable.*

If a linked deadline moves up, run the plan again. It keeps the original block if it still fits and shows how much time you have if it doesn’t. Confirming the revision updates the to-dos you already saved.

### Can I follow a competition before registration opens?

Say you want to enter next year’s modeling contest and the organizers haven’t announced the dates. Follow their site in UniLife. With a model and search configured, the app checks for new notices while it’s open. It shows the source and the date it found or what changed. Confirm the date and export it to your calendar. You can also paste a notice from your school’s WeCom group to check it against an existing reminder.

### Check it before you submit

> “The report can be two pages at most. What’s still missing from these files?”

This check found two things. The PDF was a page too long and the ZIP was missing its `README.md`. Each finding sits beside the original wording, with a draft to-do waiting for you to confirm.

![A submission check flags an extra PDF page and a missing ZIP entry, with original rule excerpts and a draft to-do](docs/screenshots/submission-demo.webp)

*The demo uses a three-page PDF and an incomplete ZIP. The model response is simulated locally. The file checks run in the app.*

The teacher’s instructions can come from a screenshot or PDF. For a blind review, you can also check a PDF for names or student IDs that might be visible. If you only revised the report, upload it again. UniLife recognizes the new file content even when the name stays the same and reuses the supporting-material results.

### When are all four of us free?

Start with slots that fit your timetable and send your group an invitation code. A reply carries their choices and an ID for that poll, so everyone keeps their own timetable. You can see how many replies are still missing. If a time works for everyone, confirm it and download the calendar event.

### Bring your own timetable

At Shenzhen University of Advanced Technology, sign in to the school’s portal in the Chrome or Edge browser you already use, then sync from your timetable page. You can also import a CSV, spreadsheet, or calendar file. Teaching-week patterns and specific class dates carry over into meeting polls, workout plans, and opportunity planning. [Import and browser extension setup (Chinese)](docs/使用指南.md#导入课表)

### Group B’s lab moved. Can I still make it?

Paste the notice about this week’s lab moving to Friday. Check your group, the original class, and the new room before applying that one change. If you have an errand first, UniLife can estimate walking time from the size of the campus and work out when you need to leave, with time for the errand and a buffer. You can enter your own walking time if you know it.

### Will 500 yuan get me to the end of the month?

The electricity bill is due Thursday and you expect to get paid for your shift over the weekend. Give UniLife the dates and amounts. It works out what you can spend per day with and without that pay coming in. It also shows the first day you might come up short on a bill.

### How do I fit three workouts into next week?

Tell UniLife how you train and what equipment you have. It can draft sessions around your classes. If you enter your details, the app can estimate an adult maintenance calorie range on your computer. You pick the daily target, and UniLife works out the split across breakfast, lunch, and dinner. Review the workout and meal plan before saving it.

| The ledger on a phone | Training on a phone |
| --- | --- |
| <img src="docs/screenshots/ledger-demo.webp" width="300" alt="Mobile ledger showing income, expenses, net balance, and remaining budget"> | <img src="docs/screenshots/training-demo.webp" width="300" alt="Mobile training page showing sessions, duration, and distance"> |

## What you can do

![The UniLife OS workspace showing today's classes, to-dos, budget, wellness and Agent tasks](docs/screenshots/workspace-demo.webp)

*The screenshot uses sample classes, to-dos, and balances.*

| Around campus | In UniLife |
| --- | --- |
| Classes and exams | Check daily and weekly timetables and upcoming exams. Import spreadsheets or calendars, use teaching-week patterns, and record one-off class changes. SUAT has a timetable sync option. |
| Competitions, exams, and calls for papers | Filter the Opportunity Calendar by field, open official notices, or upload notices from WeCom. With a chat model and Tavily configured, the open app can watch for newly announced dates and schedule changes. Confirm dates before exporting them as `.ics`. |
| Decide whether to take something on | In `接得下来吗`, bring the notice and a preparation estimate. Preview a time block over the next seven days, then save the block and deadline to-dos together. Recheck the plan when a linked deadline changes. |
| Assignments and competitions | Read requirements from a screenshot, PDF, or pasted text. Check pages, filenames, missing ZIP entries, and possible names or student IDs. Turn the fixes into a draft to-do. |
| Group meetings and campus travel | Suggest slots from your timetable, collect reply codes, and export a calendar event. Estimate how late you can set off for your next class. |
| Money and budgets | Record and edit income and expenses, import or export CSV files, and set monthly or category caps. Enter bills and expected income to see how much you can spend until month-end. |
| Training, meals, and wellness | Log workouts, time, and distance. Keep track of steps, sleep, water, and mood. Plan workouts around class and split a daily calorie target across meals. |
| To-dos and reminders | Add to-dos with deadlines and check them off in the sidebar. View and dismiss reminders for upcoming work, budgets, and wellness. |
| Trips | Organize itinerary stops and a packing list with places and costs. Check off items by hand or review them from a packing photo. |
| AI chat and image tools | Use general chat to look up records and call tools. Set chat and vision models separately. Use photos to read receipts, import timetables, or estimate food calories. |

## How the agent works

Take “Can I fit this in?” The model reads the notice, asks about anything it still needs, and decides what to look up. The app finds a free slot and checks it against the latest records when you confirm.

```mermaid
flowchart TD
    Input["Streamlit UI<br/>Chat, notices, files"] --> Context["Context for this turn<br/>Task data and recent chat"]
    Store[("Local records, task state, and receipts")] --> Context
    Context --> Harness["Agent harness<br/>Tool access, argument checks, and limits"]
    Harness <-->|"Requests and results"| Model["Your choice of chat model<br/>OpenAI-compatible API"]
    Harness <-->|"Execution and evidence"| Tools["Search, timetable queries<br/>Local calculations"]
    Harness --> Preview["Preview with evidence<br/>Confirm, recheck, and save"]
    Preview --> Store
```

### What goes into context

- **Bring in what the current turn needs.** General chat uses instructions and recent messages. It fetches timetable or ledger data through tools when needed. A task can also include source references, a rule summary, or a draft waiting for you to confirm. The model can ask for a section of a notice by its source ID. [General chat](ui/chat.py#L99) · [Task context](agent/task_runtime.py#L24)
- **Shorten older tool results first.** The app keeps recent, complete conversation turns when possible. The serialized messages in each model request have a 32,000-character limit. Older tool results shrink first. If the request is still too long, it falls back to the system instructions and the current turn. Calls and their results stay paired. One user turn can run up to five rounds and 16 tool calls. [Harness loop](agent/harness.py)
- **Pick up a task later.** Sources, reports, and confirmed actions have their own saved records. You can switch pages and come back to confirm. In the submission checker, your finished files and the names or student IDs used for matching are checked locally. The model can read the requirements and check results. [Submission workflow](agent/submission_task.py)

### A few algorithms worth a look

| What it does | How it works |
| --- | --- |
| Find uninterrupted prep time | Sort classes, meetings, and workouts, add buffers, and sweep through the gaps. Keep the old slot if it still fits after a date change. After sorting, the sweep is linear in the number of occupied intervals and daily windows. [Scheduler](modules/opportunity_plan.py) · [300-calendar comparison test](tests/test_opportunity_plan.py) |
| Recheck only what changed | Use SHA-256 fingerprints and the applicable rules to tell whether a group of files needs another check. It works even when the filename stays the same. The notice watcher uses content fingerprints to skip another model pass when it gets the same text. [File fingerprints](agent/submission_task.py#L87) · [Notice watcher](agent/opportunity_tools.py#L128) |
| See which day the money runs short | Walk through dates, subtract bills, and add expected income. At each day, calculate the daily spending the balance can support. The tightest day sets the limit, and the same pass finds the first bill you could come up short on. [Cash-flow estimate](modules/finance.py#L170) |

See the [agent and algorithm design notes](docs/agent-design.en.md) for implementation details and framework choices.

## Run it locally

Open chat from any view and ask to change a course’s workload and export this month’s ledger. Review the proposed change, then find the saved receipt and download in the same conversation. School sign-in and model credentials use local controls. [Chat capabilities and architecture (Chinese)](docs/chat-harness.md)

Paste a campus notice into the React workbench to see which signatures or documents you need before the deadline. Review the dates and approve them to add the tasks to your schedule. Drop in a blank Word or Excel form to check field mappings, spot missing evidence, and download the completed application. When you're considering another course, move the weekly workload sliders to see how much study time your timetable leaves.

The same React workspace now includes daily finance and health records, travel and tasks, submission checks, group availability, campus walking estimates, meal planning, opportunity reminders, and model settings. SUAT students can select their timetable, exams, or grades and choose **导入教务信息** to import using their usual browser. Pasting a table or importing saved HTML also works without the extension. [Browser setup and file import (Chinese)](docs/使用指南.md#深理工教务同步)

After installing the dependencies, run `bash scripts/dev.sh` to start React and FastAPI, open the workbench, and fill in your student profile. The activity drawer shows which tool is running and lets you approve or cancel proposed changes. You can also build the backend as a standalone executable. Set `UNILIFE_PORT` and `UNILIFE_DATA_DIR` to choose its listening port and storage folder. [Configuration, packaging, and acceptance tests (Chinese)](docs/API_CONTRACT.md)

The same workbench runs as a desktop app. Opening UniLife-OS starts its local service, and closing the window stops it. Schedules, conversations, and uploaded files live in your operating system’s application data directory. To build it from source, activate the backend environment, install `./backend[sidecar]`, run `python backend/build_sidecar.py` and `npm --prefix frontend ci`, then run `npm --prefix frontend run desktop -- build`. [Native build prerequisites](https://v2.tauri.app/start/prerequisites/)

Open **对话** in the React workbench to pick up a conversation. Tell the assistant you train on Wednesday evenings and it can suggest a weekly time block. Review the hours and choose **记住** to keep future tasks out of that slot. If training moves, undo the memory in the original conversation. Chat history stays on your computer across restarts. The commands below start the original Streamlit assistant, where the **AI 对话** tab is also available.

We recommend Python 3.12 in a virtual environment.

```bash
git clone https://github.com/jingyan-x/UniLife-OS.git
cd UniLife-OS
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open [127.0.0.1:8501](http://127.0.0.1:8501). For a first try, open the submission checker on the dashboard (`数据看板 → 交之前检查一下`), pick the single-PDF template (`单份 PDF`), and upload a PDF. Timetable file imports and manual bookkeeping are also available right away.

For sample data, set `APP_MODE=demo` in a `.env` file in the project root before starting the app. Demo records go in `data/demo_user_data.json` and personal records in `data/user_data.json`.

- **Model setup.** Open `AI 对话 → 模型 API 设置`. Presets include OpenAI, DeepSeek, Qwen, Doubao, Kimi, GLM, SiliconFlow, and Ollama. You can supply an OpenAI-compatible endpoint, with separate settings and connection tests for chat and images.
- **Timetable import.** Open `数据看板 → 课程表 → 导入个人课表` and use a CSV, TSV, Excel, or ICS file. SUAT students can load the `integrations/suat` extension in Chrome or Edge and sync from a signed-in timetable page. [Extension setup and supported formats (Chinese)](docs/使用指南.md#导入课表)
- **Follow official notices.** Set `TAVILY_API_KEY` in `.env` and enable tracking under `机会日历 → 我的日历`. The open app checks the original page and related notices on the same site. You can follow an opportunity before dates are announced.

UniLife is meant for one person running it locally. Records are saved on your computer. When an external model is used, it receives the data needed for that request.

## Where this came from

We first built UniLife for the 2026 AI Agent Innovation Competition. We’d like to try it in one class. The TA checks the assignment requirements, and everyone uses the same checklist before they turn in their work. If the instructor changes the page limit, students can see what changed when they open the checklist.

We’d like to see if that means fewer “please fix the file and submit it again” messages from the TA. [Pilot idea (Chinese)](docs/校园Agent竞品与产品机会.md)
