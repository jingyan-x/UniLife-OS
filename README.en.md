# UniLife OS

[简体中文](README.md) · [See it in action](#see-it-in-action) · [What you can do](#what-you-can-do) · [Run it locally](#run-it-locally) · [Technical design](docs/agent-design.en.md)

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

Start with slots that fit your timetable and send your group an invitation code. Everyone replies with their choices for those slots. You can see how many replies are still missing. If a time works for everyone, confirm it and download the calendar event.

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

We first built UniLife for the 2026 AI Agent Innovation Competition. We’d like to try it in one class. The TA checks the assignment requirements, and everyone uses the same checklist before they turn in their work. If the instructor changes the page limit, students can see what changed when they open the checklist.

We’d like to see if that means fewer “please fix the file and submit it again” messages from the TA. [Pilot idea (Chinese)](docs/校园Agent竞品与产品机会.md)
