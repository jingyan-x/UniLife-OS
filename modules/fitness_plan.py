"""Local estimates and calendar checks for an adult's weekly training and meal draft."""
from datetime import timedelta
from math import isfinite

from modules.campus_planning import BUSY, MAYBE, SLOT_FORMAT, slot_availability
from modules.course_changes import campus_time

ACTIVITY_LEVELS = {"久坐": (1.4, 1.5), "轻活动": (1.5, 1.7), "中等活动": (1.7, 1.9), "高活动": (1.9, 2.2)}
MEALS = ("早餐", "午餐", "晚餐")


def adult_estimates(profile: dict) -> dict:
    if not profile.get("eligible"):
        return {}
    age, height, weight = profile.get("age"), profile.get("height"), profile.get("weight")
    if not all(isinstance(value, (int, float)) and isfinite(value) for value in (age, height, weight)):
        return {}
    if not 18 <= age <= 100 or not 130 <= height <= 230 or not 35 <= weight <= 300:
        raise ValueError("成人公式的录入范围为 18–100 岁、130–230 cm、35–300 kg。")
    bmi = round(weight / (height / 100) ** 2, 1)
    sex, activity = profile.get("sex"), profile.get("activity")
    result = {"BMI": bmi, "BMI用途": "身高体重筛查", "体脂率": profile.get("measured_fat")}
    if result["体脂率"] is not None:
        result["体脂来源"] = "本人录入测量"
    elif sex in ("男", "女") and (waist := profile.get("waist")):
        estimate = 64 - 20 * height / waist + (12 if sex == "女" else 0)
        if 2 <= estimate <= 65:
            result.update(体脂率=round(estimate, 1), 体脂来源="RFM 围度估算（美国成人样本）")
    if sex in ("男", "女") and activity in ACTIVITY_LEVELS:
        resting = 10 * weight + 6.25 * height - 5 * age + (5 if sex == "男" else -161)
        result.update(静息估计_kcal=round(resting), 维持估计_kcal=[round(resting * factor) for factor in ACTIVITY_LEVELS[activity]],
                      活动假设=activity)
    return result


def meal_targets(target: int, shares: list) -> list[dict]:
    if type(target) is not int or not 1200 <= target <= 5000:
        raise ValueError("请在本地填入 1200–5000 kcal 的已确认每日目标。")
    if len(shares) != 3 or any(type(value) is not int or not 10 <= value <= 60 for value in shares) or sum(shares) != 100:
        raise ValueError("三餐占比须是三个 10–60 的整数，总和为 100。")
    first, second = (target * percent // 100 for percent in shares[:2])
    return [{"meal": name, "kcal": kcal} for name, kcal in zip(MEALS, (first, second, target - first - second))]


def validate_training(sessions: list, now, courses=None) -> list[dict]:
    if not 1 <= len(sessions) <= 7:
        raise ValueError("一份计划可安排 1–7 次训练。")
    rows = []
    for item in sessions:
        if not isinstance(item, dict) or set(item) != {"start", "sport", "minutes"}:
            raise ValueError("训练须包含 start、sport、minutes。")
        start, sport, minutes = campus_time(item["start"]), item["sport"], item["minutes"]
        if (start < now or start > now + timedelta(days=28) or not isinstance(sport, str)
                or not 1 <= len(sport.strip()) <= 50 or type(minutes) is not int or not 5 <= minutes <= 120):
            raise ValueError("请选择未来 28 天内的训练时间、项目与 5–120 分钟的时长。")
        rows.append((start, start + timedelta(minutes=minutes), sport.strip(), minutes))
    rows.sort()
    if (rows[-1][1].date() - rows[0][0].date()).days > 6:
        raise ValueError("请把这一版训练安排在连续七天内。")
    if any(before[1] > after[0] for before, after in zip(rows, rows[1:])):
        raise ValueError("训练时段有重叠。")
    slots = [(start, end) for start, end, _, _ in rows]
    availability = slot_availability(slots, courses)
    for (start, _, _, _), (status, reason) in zip(rows, availability):
        if status == BUSY:
            raise ValueError(f"{start:{SLOT_FORMAT}} {reason}")
    return [{"start": start.strftime(SLOT_FORMAT), "sport": sport, "minutes": minutes,
             "calendar": "待手动核对" if status == MAYBE else "课表无冲突"}
            for (start, _, sport, minutes), (status, _) in zip(rows, availability)]


def training_conflicts(training: list, now, courses=None) -> list[str]:
    sessions = [(campus_time(row["start"]), row["minutes"]) for row in training]
    upcoming = [(start, start + timedelta(minutes=minutes)) for start, minutes in sessions if start >= now]
    if not upcoming:
        return []
    return [f"{start:{SLOT_FORMAT}} · {reason}"
            for (start, _), (status, reason) in zip(upcoming, slot_availability(upcoming, courses)) if status == BUSY]
