"""Run the common campus business rules against this FastAPI workspace's SQLite data."""

from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
import json
from hashlib import sha256
import sys
from typing import Annotated, Literal
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from pydantic import Field

from ..models.contracts import Contract, Text

# The repository's shared modules are also collected on the same import path by PyInstaller.
ROOT = Path(__file__).resolve().parents[3]
if not getattr(sys, "frozen", False) and str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

from modules import finance, fitness, fitness_plan, opportunities
from modules import persistence as records
from modules.mock_data import get_travel_plan
from .calendar import reserved_blocks
from .energy_scheduler_engine import CAMPUS
from ..models.contracts import EnergyTask, ScheduleBlock

LIFE_KEYS = set(
    """extra_transactions monthly_budget monthly_budgets category_budgets health_overrides health_days
workouts fitness_plan exercise_minutes_goal step_goal exercise_weekly exercise_goal todos extra_todos
travel_overrides extra_itinerary deleted_itinerary_idxs itinerary_updates packing_checked opportunity_calendar opportunity_topics""".split()
)


@contextmanager
def business_data(store, expected=None):
    with store.transaction() as db:
        if expected is not None:
            from ..storage.local import Conflict
            rev = db.execute("SELECT value FROM meta WHERE key='revision'").fetchone()
            if (rev[0] if rev else 0) != expected:
                raise Conflict("记录已变化。")
        values = {
            key: json.loads(value)
            for key, value in db.execute("SELECT id,body FROM records WHERE kind='life'")
        }
        # Preserve existing personal records on the source install only. Separate data roots stay isolated.
        if not db.execute("SELECT 1 FROM meta WHERE key='life_initialized'").fetchone():
            old = ROOT / "data" / "user_data.json"
            if (
                not getattr(sys, "frozen", False)
                and store.root == old.parent / "workbench"
                and old.is_file()
            ):
                original = json.loads(old.read_text(encoding="utf8"))
                if not isinstance(original, dict):
                    raise ValueError("原生活记录格式有误，原文件已保留。")
                for key in LIFE_KEYS & original.keys():
                    default = records._DEFAULT_DATA[key]
                    if isinstance(default, (list, dict)) and not isinstance(
                        original[key], type(default)
                    ):
                        raise ValueError(f"原生活记录的 {key} 格式有误；原文件已保留。")
                    if key == "extra_transactions":
                        for row in original[key]:
                            if isinstance(row, dict) and not row.get("id"):
                                row["id"] = uuid4().hex
                    values.setdefault(key, original[key])
                    store._put(db, "life", key, values[key])
            db.execute("INSERT INTO meta VALUES('life_initialized',1)")
        with records.workspace_data(values) as data:
            if not db.execute("SELECT 1 FROM meta WHERE key='life_todos_projected'").fetchone():
                for row in data["extra_todos"]:
                    try:
                        day = date.fromisoformat(row["deadline"])
                        identifier = uuid5(NAMESPACE_URL, "unilife:personal-todo:" + str(row["id"]))
                        due = (
                            datetime.fromisoformat(row["deadline_at"])
                            if row.get("deadline_at")
                            else datetime.combine(
                                day, datetime.max.time().replace(second=0, microsecond=0)
                            )
                        )
                        task = EnergyTask(
                            id=identifier,
                            title=row["task"],
                            deadline=due if due.tzinfo else due.replace(tzinfo=CAMPUS),
                            estimated_minutes=15,
                            cognitive_load="low",
                            completed=data["todos"].get(str(row["id"]), row.get("done", False)),
                        )
                    except (ValueError, KeyError, TypeError):
                        continue
                    store._put(db, "task", identifier, task.model_dump(mode="json"))
                db.execute("INSERT INTO meta VALUES('life_todos_projected',1)")
            before = db.total_changes
            yield db, data
            for key in LIFE_KEYS:
                if data[key] != values.get(key, records._DEFAULT_DATA[key]):
                    store._put(db, "life", key, data[key])
            if db.total_changes > before:
                db.execute(
                    "INSERT INTO meta VALUES('revision',1) ON CONFLICT(key) DO UPDATE SET value=CAST(value AS INTEGER)+1"
                )


class Money(Contract):
    kind: Literal["money"]
    record_id: str | None = None
    title: Text
    amount: float = Field(gt=0)
    category: Text
    direction: Literal["支出", "收入"] = "支出"
    day: date | None = None
    note: str = ""


class Budget(Contract):
    kind: Literal["budget"]
    amount: float = Field(ge=0)
    month: date
    category: str | None = None


class Daily(Contract):
    kind: Literal["daily"]
    day: date
    steps: int | None = Field(default=None, ge=0, le=200000)
    sleep: float | None = Field(default=None, ge=0, le=24)
    water: int | None = Field(default=None, ge=0, le=100)
    mood: str | None = Field(default=None, max_length=40)


class Water(Contract):
    kind: Literal["water"]


class Workout(Contract):
    kind: Literal["workout"]
    record_id: str | None = None
    sport: Text
    minutes: int = Field(ge=1, le=1440)
    day: date | None = None
    distance_km: float | None = Field(default=None, ge=0)
    note: str = ""


class Todo(Contract):
    kind: Literal["todo"]
    title: Text
    deadline: date


class Tick(Contract):
    kind: Literal["tick"]
    id: UUID | int
    done: bool


class Trip(Contract):
    kind: Literal["trip"]
    destination: Text
    dates: Text
    packing_list: list[Text]


class Stop(Contract):
    kind: Literal["stop"]
    time: Text
    activity: Text
    location: Text
    cost: float = Field(default=0, ge=0)


class Pack(Contract):
    kind: Literal["pack"]
    item: Text
    checked: bool


class Reminder(Contract):
    kind: Literal["reminder"]
    title: Text
    category: Text
    when: str | None = None
    source: str = ""


class TrainingPlan(Contract):
    kind: Literal["training_plan"]
    training: list[dict] = Field(max_length=7)
    target: int = Field(ge=1200, le=5000)
    shares: list[int] = Field(min_length=3, max_length=3)


class Goals(Contract):
    kind: Literal["goals"]
    days: int = Field(ge=1, le=7)
    minutes: int = Field(ge=0, le=1440)
    steps: int = Field(ge=100, le=200000)


class Remove(Contract):
    kind: Literal["remove"]
    target: Literal["transaction", "workout", "reminder"]
    id: Text


LifeChange = Annotated[
    Money
    | Budget
    | Daily
    | Water
    | Workout
    | Todo
    | Tick
    | Trip
    | Stop
    | Pack
    | Reminder
    | TrainingPlan
    | Goals
    | Remove,
    Field(discriminator="kind"),
]


class SaveLife(Contract):
    id: UUID
    change: LifeChange


def overview(store, month=None):
    with business_data(store) as (db, data):
        tasks = [
            EnergyTask.model_validate_json(row[0])
            for row in db.execute("SELECT body FROM records WHERE kind='task'")
        ]
        native_ids = {t.id for t in tasks}
        todos = [
            {
                "id": str(t.id),
                "task": t.title,
                "deadline": t.deadline.astimezone(CAMPUS).date().isoformat(),
                "done": t.completed,
            }
            for t in sorted(tasks, key=lambda t: t.deadline)
        ]
        todos.extend(
            {**t, "done": data["todos"].get(str(t["id"]), t.get("done", False))}
            for t in data["extra_todos"]
            if uuid5(NAMESPACE_URL, "unilife:personal-todo:" + str(t["id"])) not in native_ids
        )
        return {
            "finance": finance.get_finance(month, data=data),
            "health": fitness.get_health(data=data),
            "todos": todos,
            "travel": get_travel_plan(data=data) if data["travel_overrides"].get("trip_name") else None,
            "packing_checked": data["packing_checked"],
            "reminders": opportunities.saved_reminders(data=data),
            "sports": fitness.SPORTS,
            "catalog": [x._asdict() for x in opportunities.OPPORTUNITIES],
        }


def apply_change(store, command, expected=None):
    c = command.change
    with business_data(store) as (db, data):
        digest = sha256(json.dumps(c.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()
        receipt = db.execute(
            "SELECT body FROM records WHERE kind='life_receipt' AND id=?", (str(command.id),)
        ).fetchone()
        if receipt:
            if json.loads(receipt[0]) != digest:
                raise ValueError("同一条提交编号的内容已经变化。")
            return
        rev = db.execute("SELECT value FROM meta WHERE key='revision'").fetchone()
        if expected is not None and expected != (rev[0] if rev else 0):
            from ..storage.local import Conflict

            raise Conflict("记录已变化。")
        if isinstance(c, Money):
            finance.save_transaction(
                c.title,
                c.amount,
                c.category,
                day=c.day,
                kind=c.direction,
                note=c.note,
                record_id=c.record_id,
            )
        elif isinstance(c, Budget):
            finance.set_monthly_budget(c.month, c.amount, c.category)
        elif isinstance(c, Water):
            records.increment_water()
        elif isinstance(c, Daily):
            if all(v is None for v in (c.steps, c.sleep, c.water, c.mood)):
                raise ValueError("请填写至少一项记录。")
            if c.day > datetime.now(CAMPUS).date():
                raise ValueError("不能提前填写日常记录。")
            if any(v is not None for v in (c.steps, c.sleep, c.water)):
                fitness.record_daily_metrics(c.day, steps=c.steps, sleep=c.sleep, water=c.water)
            if c.mood:
                records.save_health_day(c.day.isoformat(), {"mood": c.mood})
        elif isinstance(c, Workout):
            fitness.save_workout(
                c.sport,
                c.minutes,
                day=c.day,
                distance_km=c.distance_km,
                note=c.note,
                record_id=c.record_id,
            )
        elif isinstance(c, Todo):
            due = datetime.combine(
                c.deadline, datetime.max.time().replace(second=0, microsecond=0), CAMPUS
            )
            task = EnergyTask(
                id=command.id, title=c.title, deadline=due, estimated_minutes=15, cognitive_load="low"
            )
            store._put(db, "task", task.id, task.model_dump(mode="json"))
        elif isinstance(c, Tick):
            if isinstance(c.id, UUID):
                row = db.execute(
                    "SELECT body FROM records WHERE kind='task' AND id=?", (str(c.id),)
                ).fetchone()
                if not row:
                    raise ValueError("待办不存在。")
                task = EnergyTask.model_validate_json(row[0]).model_copy(update={"completed": c.done})
                store._put(db, "task", c.id, task.model_dump(mode="json"))
            else:
                if not any(t["id"] == c.id for t in data["extra_todos"]):
                    raise ValueError("待办不存在。")
                records.update_todo_status(c.id, c.done)
        elif isinstance(c, Trip):
            records.update_travel(
                create=not data["travel_overrides"].get("trip_name")
                or bool(data["travel_overrides"].get("deleted")),
                trip_name=c.destination,
                date=c.dates,
                packing_list=c.packing_list,
                deleted=False,
            )
        elif isinstance(c, Stop):
            if not data["travel_overrides"].get("trip_name"):
                raise ValueError("请先保存旅行目的地。")
            records.add_itinerary_item(c.time, c.activity, c.location, c.cost)
        elif isinstance(c, Pack):
            if c.item not in data["travel_overrides"].get("packing_list", []):
                raise ValueError("清单中没有这件行李。")
            records.update_packing(c.item, c.checked)
        elif isinstance(c, Goals):
            fitness.save_training_goals(c.days, c.minutes, c.steps)
        elif isinstance(c, Remove):
            {
                "transaction": finance.delete_transaction,
                "workout": fitness.delete_workout,
                "reminder": opportunities.remove_reminder,
            }[c.target](c.id)
        elif isinstance(c, Reminder):
            item = opportunities.reminder(c.title, c.category, c.when, c.source)
            opportunities.save_reminders([item])
        elif isinstance(c, TrainingPlan):
            now = datetime.now(CAMPUS)
            sessions = fitness_plan.validate_training(c.training, now, courses=[])
            previous = data["fitness_plan"].get("block_ids", [])
            blocks = [
                ScheduleBlock.model_validate_json(row[1])
                for row in db.execute("SELECT id,body FROM records WHERE kind='block'")
                if row[0] not in previous
            ]
            rules = [
                json.loads(row[0]) for row in db.execute("SELECT body FROM records WHERE kind='memory'")
            ]
            blocks.extend(reserved_blocks(rules, now.date(), now.date() + timedelta(days=30)))
            booked = []
            for session in sessions:
                a = datetime.strptime(session["start"], "%Y-%m-%d %H:%M").replace(tzinfo=CAMPUS)
                z = a + timedelta(minutes=session["minutes"])
                if any(b.start < z and b.end > a for b in blocks):
                    raise ValueError("训练与现有日程或已确认的作息冲突。")
                booked.append(
                    ScheduleBlock(
                        id=uuid5(command.id, session["start"]),
                        title=session["sport"],
                        kind="task",
                        cognitive_load="low",
                        start=a,
                        end=z,
                    )
                )
            for key in previous:
                db.execute("DELETE FROM records WHERE kind='block' AND id=?", (key,))
            for b in booked:
                store._put(db, "block", b.id, b.model_dump(mode="json"))
            data["fitness_plan"] = {
                "training": sessions,
                "meals": fitness_plan.meal_targets(c.target, c.shares),
                "target_kcal": c.target,
                "block_ids": [str(b.id) for b in booked],
            }
        store._put(db, "life_receipt", command.id, digest)
