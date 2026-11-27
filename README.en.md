# UniLife OS

[简体中文](README.md) · [What you can do](#what-you-can-do) · [What we built in](#what-we-built-in) · [Run it locally](#run-it-locally)

UniLife OS is our campus assistant for your own computer. Open it to find your class, check an exam date, log what you spent, or pick up a travel plan. For things that take a few steps, like checking an assignment before you submit it or getting your lab group together, you can start a task in chat and come back to it.

![The UniLife OS workspace showing today's classes, to-dos, budget, wellness and Agent tasks](docs/screenshots/workspace-demo.webp)

*The screenshot uses sample classes, to-dos, and balances.*

## What you can do

| Around campus | In UniLife |
| --- | --- |
| Classes and exams | Check daily and weekly timetables and upcoming exams. Import spreadsheets or calendars, use teaching-week patterns, and record one-off class changes. SUAT has a timetable sync option. |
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

## What we built in

### Recheck the files you just fixed

> “The report can be two pages at most. What’s still missing from these files?”

This check found two things. The PDF was a page too long and the ZIP was missing its `README.md`. Each finding sits beside the original wording, with a draft to-do waiting for you to confirm.

![A submission check flags an extra PDF page and a missing ZIP entry, with original rule excerpts and a draft to-do](docs/screenshots/submission-demo.webp)

*The demo uses a three-page PDF and an incomplete ZIP. The model response is simulated locally. The file checks run in the app.*

You can add the requirements first and come back with the finished files later. The model extracts rules, and the local checker counts pages, checks filenames and ZIP contents, and looks for identifying information. Swap in a revised report with the same filename and UniLife checks that group of files again while reusing the supporting-material results. A to-do is shown as a draft first. Confirming twice returns the same saved item.

### Start the group poll with your timetable

Use your own timetable to suggest slots and ask your group to reply. The group exchanges availability choices through reply codes that include a deduplication ID. See how many replies are still missing, then confirm a slot everyone can make and export it to your calendar.

### Apply a class change to a specific date

A notice might say Group B is moving to the lab next week. Check your group and the original class first, then review the old and new times and any clashes. Confirming updates that particular class date. For the walk, you can enter a time you’ve measured or estimate it using the campus size, with time for errands and a buffer.

### Plan around the records you already have

The end-of-month estimate treats money you have, bills still due, and expected deposits separately. If the ledger changes, the estimate has to be refreshed before you confirm the budget. Workouts are checked against your timetable, and workout and meeting plans are checked for overlaps at draft and confirmation. Meal targets use the daily calorie total you enter.

## How a task picks up where you left off

Each task keeps its sources, latest report or plan, and any action waiting for you to confirm. You can switch tasks and bring the files back when you’re ready to check them again. The model gets tools for the current task. The app checks files and time slots locally, and writes the to-do, budget, or class change once you confirm it. [Task design and integration checks (Chinese)](docs/校园Agent任务编排设计.md)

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

UniLife is meant for one person running it locally. Records are saved on your computer. When an external model is used, it receives the data needed for that request.

## Where this came from

UniLife began as our entry for the 2026 AI Agent Innovation Competition. The next thing we want to try is a shared submission checklist for a real course, reviewed by the teaching assistant. Students could run their own files against the same checklist and see what changed when the rules were revised. We’d like to count how many submissions get sent back during a trial. [Pilot notes (Chinese)](docs/校园Agent竞品与产品机会.md)

For the code, start with `app.py`. The UI is in `ui/`, agent tools in `agent/`, and local feature logic in `modules/`. Run `python -m pytest` for the regression suite. [Interface design notes (Chinese)](docs/设计系统.md)
