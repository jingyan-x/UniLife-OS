"""Check a submission package against explicit rules using local file metadata."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fnmatch import fnmatchcase
from io import BytesIO
from pathlib import PurePosixPath
import re
from zipfile import BadZipFile, ZipFile

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from modules.submission_documents import IdentityTerms, identify_leaks, inspect_pdf_identity, open_pdf

MAIN = "主文件"
SUPPORT = "支撑材料"
GROUPS = (MAIN, SUPPORT)
COUNT = "文件数量"
FORMAT = "文件扩展名"
NAME = "文件名"
SIZE = "单文件大小（MB）"
MEMBERS = "ZIP 内必需文件"
MANUAL = "人工核对"
PDF_PAGES = "PDF 总页数上限"
BODY_PAGES = "PDF 正文页数上限"
ANONYMITY = "姓名和学号检查"
KINDS = (COUNT, FORMAT, NAME, SIZE, MEMBERS, PDF_PAGES, BODY_PAGES, ANONYMITY, MANUAL)
MAX_RULES = 16
MAX_FILE_MB = 50
MAX_FILES_PER_GROUP = 12

PASS = "通过"
FAIL = "需修改"
REVIEW = "待确认"
_NAME_ID_FILENAME = re.compile(r"(?:^|[ _-])[\u3400-\u9fff·]{2,6}[_-][0-9]{7,16}(?:[_.-]|$)")


@dataclass(frozen=True)
class SubmissionRule:
    group: str
    kind: str
    value: str
    evidence: str = ""


@dataclass(frozen=True)
class SubmissionFile:
    name: str
    content: bytes | memoryview


@dataclass(frozen=True)
class CheckResult:
    status: str
    group: str
    rule: str
    detail: str
    evidence: str = ""


TEMPLATES = {
    "单份 PDF": (
        SubmissionRule(MAIN, COUNT, "1"), SubmissionRule(MAIN, FORMAT, ".pdf"),
        SubmissionRule(SUPPORT, COUNT, "0"),
    ),
    "报告 PDF + 支撑材料 ZIP": (
        SubmissionRule(MAIN, COUNT, "1"), SubmissionRule(MAIN, FORMAT, ".pdf"),
        SubmissionRule(SUPPORT, COUNT, "1"), SubmissionRule(SUPPORT, FORMAT, ".zip"),
    ),
    "自定义规则": (),
}


def parse_rules(rows: Sequence[Mapping]) -> list[SubmissionRule]:
    if not 1 <= len(rows) <= MAX_RULES:
        raise ValueError(f"请填写 1–{MAX_RULES} 条检查规则。")
    rules = []
    for index, row in enumerate(rows, 1):
        if not isinstance(row, Mapping):
            raise ValueError(f"第 {index} 条规则的格式无效。")
        group, kind, value, evidence = (row.get(key, "") for key in ("group", "kind", "value", "evidence"))
        if group not in GROUPS or kind not in KINDS:
            raise ValueError(f"第 {index} 条规则请选择材料组和检查项。")
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 300:
            raise ValueError(f"第 {index} 条规则的要求须为 1–300 字。")
        if evidence is None:
            evidence = ""
        if not isinstance(evidence, str) or len(evidence) > 400:
            raise ValueError(f"第 {index} 条规则的原文依据须为 400 字以内的文本。")
        rule = SubmissionRule(group, kind, value.strip(), evidence.strip())
        try:
            _rule_value(rule)
        except ValueError as exc:
            raise ValueError(f"第 {index} 条规则：{exc}") from exc
        rules.append(rule)
    return rules


def _split(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in re.split(r"[,，、\n]", value) if part.strip())


def _rule_value(rule: SubmissionRule):
    value = rule.value
    if rule.kind == COUNT:
        match = re.fullmatch(r"([0-9]{1,2})(?:\s*[-–]\s*([0-9]{1,2}))?", value)
        if match:
            first, last = int(match[1]), int(match[2] or match[1])
            if first <= last <= MAX_FILES_PER_GROUP:
                return first, last
        raise ValueError(f"文件数量填 0–{MAX_FILES_PER_GROUP} 内的整数或范围，例如 1 或 0-2。")
    if rule.kind == FORMAT:
        choices = tuple("." + ext.lstrip(".").lower() for ext in _split(value))
        if choices and all(re.fullmatch(r"\.[a-z0-9][a-z0-9.]{0,15}", ext) for ext in choices):
            return choices
        raise ValueError("扩展名用逗号分隔，例如 .pdf, .docx。")
    if rule.kind == SIZE:
        try:
            limit = Decimal(value)
            if limit.is_finite() and 0 < limit <= MAX_FILE_MB:
                return limit
        except InvalidOperation:
            pass
        raise ValueError(f"单文件大小填大于 0 且不超过 {MAX_FILE_MB} 的 MB 数值。")
    if rule.kind == NAME:
        if any(token in value for token in ("/", "\\", "\n", "\r", "\0")):
            raise ValueError("规则只填写文件名，使用 * 或 ? 表示通配字符。")
        return value
    if rule.kind == MEMBERS:
        names = _split(value)
        if names and all(_archive_path(name) for name in names):
            return names
        raise ValueError("ZIP 内容填压缩包内的相对文件名或路径，多个项目用逗号分隔。")
    if rule.kind in (PDF_PAGES, BODY_PAGES):
        if re.fullmatch(r"[0-9]{1,4}", value) and int(value) > 0:
            return int(value)
        raise ValueError("页数上限填写正整数。")
    if rule.kind == ANONYMITY and value != "启用":
        raise ValueError("姓名和学号检查的规则值填写「启用」。")
    return value


def _archive_path(name: str) -> str | None:
    if "\\" in name or "\0" in name or re.match(r"^[A-Za-z]:", name):
        return None
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or not path.name:
        return None
    return path.as_posix()


def check_submission(rules: Sequence[SubmissionRule], files: Mapping[str, Sequence[SubmissionFile]], *,
                     body_range: tuple[int, int] | None = None, identities: IdentityTerms = IdentityTerms(),
                     scan_identities: bool = False) -> list[CheckResult]:
    results: list[CheckResult] = []
    zip_cache: dict[int, tuple[str, set[str]]] = {}
    pdf_cache: dict[int, tuple[PdfReader | None, int, str]] = {}
    anonymous_groups = {rule.group for rule in rules if rule.kind == ANONYMITY}
    if scan_identities:
        added_groups = [group for group in GROUPS if files.get(group) and group not in anonymous_groups]
        rules = [*rules, *(SubmissionRule(group, ANONYMITY, "启用") for group in added_groups)]
        anonymous_groups.update(added_groups)
    count_ranges = {group: [_rule_value(rule) for rule in rules if rule.group == group and rule.kind == COUNT]
                    for group in GROUPS}
    optional_groups = {group for group, ranges in count_ranges.items() if ranges and all(low == 0 for low, _ in ranges)}
    for rule in rules:
        group_files = files.get(rule.group, ())
        value = _rule_value(rule)

        def result(status: str, detail: str) -> CheckResult:
            return CheckResult(status, rule.group, rule.kind, detail, rule.evidence)

        if rule.kind == COUNT:
            minimum, maximum = value
            count = len(group_files)
            status = PASS if minimum <= count <= maximum else FAIL
            results.append(result(status, f"实际 {count} 个，要求 {rule.value} 个。"))
        elif rule.kind == MANUAL:
            results.append(result(REVIEW, rule.value))
        elif not group_files:
            if rule.group not in optional_groups:
                results.append(result(REVIEW, "该材料组还没有文件。"))
        else:
            for index, file in enumerate(group_files, 1):
                if rule.kind in (PDF_PAGES, BODY_PAGES):
                    range_for_file = body_range if len(group_files) == 1 else None
                    status, detail = _check_pdf_pages(file, value, pdf_cache,
                                                      range_for_file if rule.kind == BODY_PAGES else None,
                                                      body=rule.kind == BODY_PAGES)
                elif rule.kind == ANONYMITY:
                    status, detail = _check_identity(file, identities, pdf_cache, zip_cache)
                else:
                    status, detail = _check_file(rule.kind, value, file, zip_cache)
                display = f"材料 {index}" if rule.group in anonymous_groups else file.name
                results.append(result(status, f"{display} · {detail}"))

    for group in GROUPS:
        if files.get(group) and not any(rule.group == group and rule.kind != MANUAL for rule in rules):
            results.append(CheckResult(REVIEW, group, "材料规则", "这组文件还没有可执行的检查规则。"))
    for group in GROUPS:
        for index, file in enumerate(files.get(group, ()), 1):
            display = f"材料 {index}" if group in anonymous_groups else file.name
            if not file.content:
                results.append(CheckResult(FAIL, group, "文件可用性", f"{display} · 文件为空。"))
            elif file.name.lower().endswith(".zip") and id(file) not in zip_cache:
                issue, entries = _read_zip_directory(file.content)
                results.append(CheckResult(FAIL if issue else PASS, group, "ZIP 目录",
                                           f"{display} · {issue or f'可读取 {len(entries)} 个文件条目。'}"))
            elif file.name.lower().endswith(".pdf"):
                _, count, issue = _pdf_info(file, pdf_cache)
                results.append(CheckResult(FAIL if issue else PASS, group, "PDF 页数",
                                           f"{display} · {issue or f'共 {count} 页。'}"))
    return results


def _pdf_info(file: SubmissionFile, cache: dict[int, tuple[PdfReader | None, int, str]]):
    key = id(file)
    if key not in cache:
        try:
            reader = open_pdf(file.content)
            count = len(reader.pages)
            cache[key] = (reader, count, "" if count else "PDF 没有可读页面。")
        except ValueError as exc:
            cache[key] = (None, 0, str(exc))
        except (PdfReadError, KeyError, RecursionError):
            cache[key] = (None, 0, "无法读取 PDF 页数。")
    return cache[key]


def _check_pdf_pages(file, limit, cache, page_range, *, body):
    if not file.name.lower().endswith(".pdf"):
        return REVIEW, "上传 PDF 后可核对页数。"
    _, total, issue = _pdf_info(file, cache)
    if issue:
        return FAIL, issue
    if not body:
        return (PASS if total <= limit else FAIL), f"实际总页数 {total}，上限 {limit}。"
    if not page_range or not 1 <= page_range[0] <= page_range[1] <= total:
        return REVIEW, f"PDF 共 {total} 页。请确认正文在 PDF 中的起止页，再核对 {limit} 页上限。"
    start, end = page_range
    count = end - start + 1
    return (PASS if count <= limit else FAIL), f"第 {start}–{end} 页为正文，共 {count} 页，上限 {limit}。"


def _check_identity(file, terms, pdf_cache, zip_cache):
    found, hints = identify_leaks(file.name, terms, labeled_fields=False)
    found = [f"文件名含{mark}" for mark in found]
    if _NAME_ID_FILENAME.search(file.name):
        hints.append("文件名疑似含姓名与学号组合")
    unchecked = []
    if file.name.lower().endswith(".pdf"):
        reader, _, issue = _pdf_info(file, pdf_cache)
        if issue:
            unchecked.append(issue)
        else:
            try:
                exact, possible, skipped = inspect_pdf_identity(reader, terms)
                found.extend(exact)
                hints.extend(possible)
                unchecked.extend(skipped)
            except (PdfReadError, KeyError, ValueError, RecursionError):
                unchecked.append("PDF 部分文本或元数据无法检查。")
    elif file.name.lower().endswith(".zip"):
        if id(file) not in zip_cache:
            zip_cache[id(file)] = _read_zip_directory(file.content)
        issue, entries = zip_cache[id(file)]
        if issue:
            unchecked.append(issue)
        else:
            marks = set()
            for entry in entries:
                marks.update(identify_leaks(entry, terms, labeled_fields=False)[0])
            if any(_NAME_ID_FILENAME.search(PurePosixPath(entry).name) for entry in entries):
                hints.append("ZIP 内文件名疑似含姓名与学号组合")
            found.extend(f"ZIP 文件路径含{mark}" for mark in sorted(marks))
            unchecked.append("已核对 ZIP 内文件路径，压缩包里的正文需人工检查。")
    else:
        unchecked.append("已核对文件名，正文可另存为 PDF 检查。")
    if found:
        return FAIL, "。".join((*found[:10], *unchecked))
    if hints or unchecked:
        return REVIEW, "。".join((*hints[:10], *unchecked))
    return PASS, "可读 PDF 文本、文件名及常用元数据中未发现匹配项。"


def _check_file(kind: str, value, file: SubmissionFile, zip_cache: dict[int, tuple[str, set[str]]]) -> tuple[str, str]:
    if kind == FORMAT:
        matches = any(file.name.lower().endswith(ext) for ext in value)
        return (PASS if matches else FAIL), f"扩展名要求 {' / '.join(value)}。"
    if kind == NAME:
        matches = fnmatchcase(file.name, value)
        return (PASS if matches else FAIL), f"命名要求 {value}。"
    if kind == SIZE:
        size = len(file.content)
        matches = size <= value * 1_000_000
        return (PASS if matches else FAIL), f"大小 {size:,} 字节，上限 {value} MB。"

    if not file.name.lower().endswith(".zip"):
        return REVIEW, "请使用 ZIP 核对压缩包内的文件。"
    cache_key = id(file)
    if cache_key not in zip_cache:
        zip_cache[cache_key] = _read_zip_directory(file.content)
    issue, entries = zip_cache[cache_key]
    if issue:
        return FAIL, issue
    missing = [name for name in value if _archive_path(name) not in entries
               and not ("/" not in name and any(PurePosixPath(entry).name == name for entry in entries))]
    if missing:
        return FAIL, "压缩包缺少 " + "、".join(missing) + "。"
    return PASS, "找到 " + "、".join(value) + "。"


def _read_zip_directory(content: bytes | memoryview) -> tuple[str, set[str]]:
    try:
        with ZipFile(BytesIO(content)) as archive:
            files = archive.infolist()
            if len(files) > 5000:
                return "压缩包条目超过 5000 个，请精简后检查。", set()
            names = {_archive_path(info.filename) for info in files if not info.is_dir()}
    except (BadZipFile, OSError, UnicodeError, ValueError):
        return "无法读取 ZIP 文件目录，请重新压缩。", set()
    if None in names:
        return "压缩包含无效文件路径，请重新压缩。", set()
    return "", names
