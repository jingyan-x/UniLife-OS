# UniLife OS

[简体中文](README.md)

The assignment brief is in a class group chat. Your finished PDF is on your laptop. Drop both into UniLife OS and you can check the page limit, filename, and anonymity rules before you submit. The report marks anything that still needs a human look.

We built UniLife OS for that kind of small campus chore. You can open it to see where your afternoon class is or log what you spent at lunch. When you need to find a time all four lab partners can make, start by saying what you need in chat.

![The UniLife OS home screen with today's classes, the campus mascot, and the task picker](docs/screenshots/workspace-demo.webp)

*The screenshot uses demo classes, to-dos, and balances.*

## A few things to try

- “The main text has to fit in 20 pages. Can I submit this PDF and ZIP?” Upload the brief and the files to check pages, naming, missing files, and possible names or student IDs.
- “Find us 45 minutes before Friday to go over the lab report.” Send the suggested slots to your group, collect their reply codes, and export a calendar event once everyone agrees.
- “I have 500 yuan left and a 90-yuan bill due this week. What can I spend each day until the end of the month?” Compare the numbers with and without expected deposits. Review the proposed budget before you save it.
- “I want to train twice next week. Fit it around my classes and work out calories for three meals.” UniLife checks your timetable and splits the daily intake target you’ve entered.

You can also check whether a rescheduled class applies to your group and estimate whether you have time to walk there from lunch. The ledger supports CSV files, and the training log lets you add time and distance after a workout. To-dos and trip packing lists have their own checkboxes.

## Run it on your computer

We recommend Python 3.12 in a virtual environment.

```bash
git clone https://github.com/jingyan-x/UniLife-OS.git
cd UniLife-OS
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open [127.0.0.1:8501](http://127.0.0.1:8501). You can start with timetable file imports, manual bookkeeping, and submission checks based on rules you enter.

To try sample data, add `APP_MODE=demo` to a `.env` file in the project root and restart the app. The demo writes to `data/demo_user_data.json`. Your regular records go in `data/user_data.json`.

## Connect a model and import your timetable

- **Model setup.** Open AI Chat → Model API Settings (`AI 对话 → 模型 API 设置`). Pick a provider, fill in the model ID, Base URL, and API key, then test the connection. Presets include OpenAI, DeepSeek, Qwen, Doubao, Kimi, GLM, SiliconFlow, and Ollama. You can also enter a custom OpenAI-compatible endpoint. Chat and image recognition have separate settings.
- **Timetable.** Go to the timetable section of the dashboard and open the import panel (`数据看板 → 课程表 → 导入个人课表`). It accepts CSV, TSV, Excel, and ICS files. SUAT students can load the `integrations/suat` extension in Chrome or Edge and sync from the timetable page they already use.

UniLife is designed for one person running it locally. Your records are saved on your machine. When you use an external model, the data needed for that request is sent to the provider you’ve selected.

The [usage guide](docs/使用指南.md) has more detail on SUAT setup, teaching weeks, and what the submission checker can read. It’s in Chinese, like the app’s interface.

## If you’re reading the code

Start with `app.py`. The pages live in `ui/`, model and tool coordination in `agent/`, and everyday features such as timetables, the ledger, and health records in `modules/`. Run `python -m pytest` to check the project.

UniLife began as our entry for the 2026 AI Agent Innovation Competition. We’ve kept notes on [how the tasks work](docs/校园Agent任务编排设计.md) and [how the interface came together](docs/设计系统.md).
