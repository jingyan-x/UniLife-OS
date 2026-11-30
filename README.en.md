# UniLife OS

[简体中文](README.md) · [See it in action](#see-it-in-action) · [What you can do](#what-you-can-do) · [Run it locally](#run-it-locally) · [Technical design](docs/agent-design.en.md)

> “The competition closes Friday, but my department needs the materials by Wednesday. Can I fit that in around my labs?”

UniLife OS is the campus agent we built to run on your own computer. Give it the notice and it can find the first step you need to take, check your timetable, and put together a plan you can approve. The same workspace is where you can find your classroom, track spending, get a group together, or plan a workout.

## See it in action

### Can I fit this in?

Bring the notice and an estimate of how long you need to prepare. UniLife pulls out the department review and the final submission date, shows where each came from, and finds a continuous block around your classes, confirmed meetings, and workouts. Confirm once to save the preparation block and the deadline to-dos together.

![A planning preview with a preparation block, department review, final deadline, and confirmation button](docs/screenshots/opportunity-plan-demo.webp)

*The app calculated this plan from a sample notice and timetable.*

Follow the official source in the Opportunity Calendar and UniLife can check for new announcements while the app is open. If a deadline moves up, run the plan again. It keeps the original block if there’s still enough time. If time is tight, you’ll see how much is available. Confirming the revision updates your existing to-dos.

### Check it before you submit

> “The report can be two pages at most. What’s still missing from these files?”

This check found two things. The PDF was a page too long and the ZIP was missing its `README.md`. Each finding sits beside the original wording, with a draft to-do waiting for you to confirm.

![A submission check flags an extra PDF page and a missing ZIP entry, with original rule excerpts and a draft to-do](docs/screenshots/submission-demo.webp)

*The demo uses a three-page PDF and an incomplete ZIP. The model response is simulated locally. The file checks run in the app.*

If you only revised the report, upload it again and pick up where you left off. UniLife recognizes the new file content even when the name stays the same and reuses the supporting-material results.

### When are all four of us free?

Start with slots that fit your timetable and send your group an invitation code. Once the replies are in, see which slots work for everyone. Confirm one and download the calendar event. For a class change, check your group and the original class before updating that one occurrence.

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

| Finance on a phone | Training on a phone |
| --- | --- |
| <img src="docs/screenshots/ledger-demo.webp" width="300" alt="Mobile ledger showing income, expenses, net balance, and remaining budget"> | <img src="docs/screenshots/training-demo.webp" width="300" alt="Mobile training page showing sessions, duration, and distance"> |

## Run it locally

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

## How a task picks up where you left off

Each task keeps its sources, latest result, and any action waiting for you to confirm. Switch tasks and bring the files back when you’re ready to check them again. The model reads the notice and chooses tools. The app checks files and time slots locally and saves changes on confirmation. The technical notes cover scheduling, receipts that tie a confirmation to the saved records, and frameworks worth borrowing from as the workflows grow. [Agent and algorithm design](docs/agent-design.en.md)

## Where this came from

UniLife began as our entry for the 2026 AI Agent Innovation Competition. The next thing we want to try is a shared submission checklist for a real course, reviewed by the teaching assistant. Students could run their own files against the same checklist and see what changed when the rules were revised. We’d like to count how many submissions get sent back during a trial. [Pilot notes (Chinese)](docs/校园Agent竞品与产品机会.md)

For the code, start with `app.py`. The UI is in `ui/`, agent tools in `agent/`, and local feature logic in `modules/`. Run `python -m pytest` for the regression suite. [Interface design notes (Chinese)](docs/设计系统.md)
