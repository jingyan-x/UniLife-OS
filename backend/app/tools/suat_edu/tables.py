"""Shared, offline normalization for row-based timetables."""
import csv
import math
import re
from datetime import date, datetime
from io import StringIO
from unicodedata import normalize

WEEKDAYS = tuple(f"周{day}" for day in "一二三四五六日")
SUAT_PORTAL = "https://jw.suat-sz.edu.cn/home/#/home"
SUAT_TIMETABLE = "https://jw.suat-sz.edu.cn/student/for-std/course-table"
MAX_BYTES = 4 * 1024 * 1024
MAX_ROWS = 3000

_HEADERS = {
    "course": ("课程", "课程名称", "课程名", "教学班名称", "course", "name", "summary"),
    "weekday": ("星期", "星期几", "上课星期", "周几", "weekday", "day"),
    "time": ("时间", "上课时间", "上课节次", "节次", "time", "period"),
    "start": ("开始时间", "上课开始时间", "start", "starttime"),
    "end": ("结束时间", "上课结束时间", "end", "endtime"),
    "first_period": ("开始节次", "开始节数", "开始节"),
    "last_period": ("结束节次", "结束节数", "结束节"),
    "location": ("地点", "上课地点", "教室", "教学地点", "教室名称", "location", "room"),
    "teacher": ("教师", "教师姓名", "任课教师", "教师名称", "授课教师", "老师", "teacher"),
    "type": ("类型", "课程类型", "课程性质", "课程类别", "type"),
    "weeks": ("周次", "上课周次", "教学周", "周数", "weeks"),
    "date": ("日期", "上课日期", "date"),
    "course_code": ("课程代码", "课程编号", "coursecode"),
    "credits": ("学分", "课程学分", "credits"),
}
_DAY = re.compile(r"(?:星期|礼拜|周|週)([一二三四五六日天1-7])")
_CLOCK = re.compile(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?(?!\d)")
_PERIOD = re.compile(r"^(?:第\s*)?(\d{1,2})(?:\s*[-~至、,]\s*(\d{1,2}))*\s*节?$")


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _normalized(value) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return normalize("NFKC", _text(value)).strip()


def _header(value) -> str:
    return re.sub(r"[\s_-]", "", _normalized(value).lstrip("\ufeff").lower())


def _weekday(value, time_text) -> str:
    text = _normalized(value)
    found = _DAY.search(text or time_text)
    if found:
        text = found[1]
    days = dict(zip("一二三四五六日天1234567", (*WEEKDAYS, WEEKDAYS[-1], *WEEKDAYS)))
    days.update({name: WEEKDAYS[i] for i, name in enumerate(("mon", "tue", "wed", "thu", "fri", "sat", "sun"))})
    short = text.lower()[:3] if text.isascii() and text.isalpha() else text
    if short not in days:
        raise ValueError("缺少有效星期，例如周一、1 或 Monday")
    return days[short]


def _time(value, start, end) -> str:
    text = _normalized(value)
    items = _CLOCK.findall(text)
    if len(items) != 2 and start and end:
        items = _CLOCK.findall(f"{_normalized(start)} {_normalized(end)}")
    if len(items) == 2:
        first, last = (f"{int(hour):02}:{minute}" for hour, minute in items)
        if first < last:
            return f"{first}-{last}"
    period = _PERIOD.fullmatch(_DAY.sub("", text).strip())
    if period:
        numbers = []
        for group in re.split(r"[、,]", period[0]):
            bounds = [int(n) for n in re.findall(r"\d+", group)]
            if len(bounds)>2 or not 1 <= bounds[0] <= bounds[-1] <= 30:
                raise ValueError("节次范围无效")
            numbers.extend(range(bounds[0], bounds[-1]+1))
        if numbers == sorted(set(numbers)):
            if len(numbers)==1:
                return f"第{numbers[0]}节"
            if not re.search("[、,]", period[0]) and numbers[-1]-numbers[0]+1==len(numbers):
                return f"第{numbers[0]}-{numbers[-1]}节"
            return f"第{'、'.join(map(str,numbers))}节"
    raise ValueError("时间须填写 08:30-10:00，或第 1-2 节")


def _weeks(value) -> list[int]:
    text = _normalized(value).replace("—", "-").replace("–", "-")
    text = re.sub(r"\s+|第|周", "", text)
    numbers: set[int] = set()
    for item in re.split(r"[,、;]", text):
        match = re.fullmatch(r"(\d{1,2})(?:[-~至](\d{1,2}))?(?:\(([单双])(?:周)?\)|([单双]))?", item)
        if not match:
            raise ValueError("周次须填写 1-16、1-16(单周) 或 1,3,5")
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= 53:
            raise ValueError("周次须在 1 至 53 之间")
        parity = {"单": 1, "双": 0}.get(match[3] or match[4])
        numbers.update(n for n in range(first, last + 1) if parity is None or n % 2 == parity)
    if not numbers:
        raise ValueError("周次未包含任何上课周")
    return sorted(numbers)


def _course(row: dict, term_start: date | None) -> dict:
    name = _text(row.get("course"))
    if not name:
        raise ValueError("缺少课程名称")
    raw_date = row.get("date")
    lesson_date = None
    if _text(raw_date):
        try:
            lesson_date = (raw_date.date() if isinstance(raw_date, datetime) else
                           datetime.strptime(_normalized(raw_date).replace("/", "-"), "%Y-%m-%d").date())
        except ValueError as exc:
            raise ValueError("日期须为 YYYY-MM-DD") from exc
    weekday = WEEKDAYS[lesson_date.weekday()] if lesson_date else _weekday(row.get("weekday"), _normalized(row.get("time")))
    time_value = row.get("time")
    first_period, last_period = _normalized(row.get("first_period")), _normalized(row.get("last_period"))
    if not _text(time_value) and first_period and last_period:
        time_value = f"第{first_period}节" if first_period == last_period else f"第{first_period}-{last_period}节"
    record = {"course": name, "weekday": weekday,
              "time": _time(time_value, row.get("start"), row.get("end")),
              "location": _text(row.get("location")), "teacher": _text(row.get("teacher")),
              "type": _text(row.get("type")) or "未分类"}
    if any(len(value) > 240 for value in record.values()):
        raise ValueError("单个课程字段最多 240 字符")
    if code := _normalized(row.get("course_code")):
        if len(code) > 120:
            raise ValueError("课程代码过长")
        record["course_code"] = code
    if credit := _normalized(row.get("credits")):
        try:
            number = float(credit)
        except ValueError:
            raise ValueError("学分须为数值") from None
        if not math.isfinite(number) or not 0 <= number <= 40:
            raise ValueError("学分超出范围")
        record["credits"] = number
    if lesson_date:
        record["date"] = lesson_date.isoformat()
    elif _text(row.get("weeks")):
        if term_start is None:
            raise ValueError("文件包含周次，请填写教学第 1 周的周一")
        record["weeks"] = _weeks(row["weeks"])
        record["term_start"] = term_start.isoformat()
    return record


def _tabular_rows(sheets, term_start: date | None) -> list[dict]:
    for rows in sheets:
        indices: dict[int, str] = {}
        courses: list[dict] = []
        errors: list[str] = []
        for index, row in enumerate(rows, 1):
            if not indices:
                if index > 20:
                    break
                headers = {_header(cell): i for i, cell in enumerate(row)}
                for key, names in _HEADERS.items():
                    if (column := next((headers[name] for name in names if name in headers), None)) is not None:
                        indices[column] = key
                keys = set(indices.values())
                if "course" not in keys or not ("time" in keys or {"start", "end"} <= keys or
                                                {"first_period", "last_period"} <= keys):
                    indices.clear()
                continue
            fields = {key: row[i] for i, key in indices.items() if i < len(row)}
            if not any(_text(value) for value in fields.values()):
                continue
            if len(courses) + len(errors) >= MAX_ROWS:
                raise ValueError(f"一次最多导入 {MAX_ROWS} 行课程")
            try:
                courses.append(_course(fields, term_start))
            except ValueError as exc:
                errors.append(f"第 {index} 行：{exc}")
        if errors:
            raise ValueError("；".join(errors[:6]) + (f"（共 {len(errors)} 行有误）" if len(errors) > 6 else ""))
        if courses:
            return courses
    raise ValueError("找不到课程明细表。请使用一行一节课的表格，包含课程名称、星期和时间。")


def _delimited(payload: bytes) -> list:
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            content = payload.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("CSV 请使用 UTF-8 或 GB18030 编码")
    if "\0" in content:
        raise ValueError("文件不是有效的文本表格")
    delimiter = "\t" if any("\t" in line for line in content.splitlines()[:20]) else ","
    return [csv.reader(StringIO(content), delimiter=delimiter, strict=True)]


def parse_csv(payload: bytes, term_start: date) -> list[dict]:
    if not payload or len(payload) > MAX_BYTES:
        raise ValueError("请选择 4 MB 以内的非空课表")
    return _tabular_rows(_delimited(payload), term_start)
