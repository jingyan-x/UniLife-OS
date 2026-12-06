"""Discover writable locations and fill approved values without executing template content."""

import re
from dataclasses import dataclass
from io import BytesIO
from string import Formatter
from zipfile import ZIP_DEFLATED, ZipFile

from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader, PdfWriter

from ..agents.harness import RequestError

MARK = re.compile(r"\{\{\s*([^{}]{1,80}?)\s*\}\}")


@dataclass
class Slot:
    label: str
    target: object
    marker: str | None


class Template:
    def __init__(self, suffix, content):
        self.suffix = suffix
        self.slots = {}
        if suffix == ".docx":
            self.file = Document(BytesIO(content))
            for index, p in enumerate(self.file.paragraphs):
                self._markers(f"p{index + 1}", p, p.text)
            for i, table in enumerate(self.file.tables):
                for r, row in enumerate(table.rows):
                    for c, cell in enumerate(row.cells):
                        key = f"t{i + 1}.r{r + 1}.c{c + 1}"
                        for j, p in enumerate(cell.paragraphs):
                            self._markers(f"{key}.p{j + 1}", p, p.text)
                        if not cell.text.strip():
                            hints = ([row.cells[c - 1].text] if c else []) + (
                                [table.cell(0, c).text] if r else []
                            )
                            if label := " / ".join(s for s in hints if s.strip()):
                                self.slots[key] = Slot(label[:160], cell.paragraphs[0], None)
        else:
            self.file = load_workbook(BytesIO(content), keep_links=False)
            for sheet in self.file.worksheets:
                if sheet.max_row * sheet.max_column > 50000 or sheet.max_column > 256:
                    raise RequestError(422, "template_size", "请选择 5 万个单元格以内的表单。")
                rows, cols = sheet.max_row, sheet.max_column
                for row in sheet.iter_rows(max_row=rows + 1, max_col=cols):
                    for cell in row:
                        if cell.__class__.__name__ == "MergedCell" or cell.data_type == "f":
                            continue
                        key = f"{sheet.title}!{cell.coordinate}"
                        if isinstance(cell.value, str):
                            self._markers(key, cell, cell.value)
                        elif cell.value is None and cell.row <= max(rows, 2):
                            hints = [sheet.cell(cell.row, cell.column - 1).value] if cell.column > 1 else []
                            if cell.row > 1:
                                hints.append(sheet.cell(1, cell.column).value)
                            if label := " / ".join(
                                str(x) for x in hints if isinstance(x, str) and x.strip()
                            ):
                                self.slots[key] = Slot(label[:160], cell, None)
        if len(self.slots) > 500:
            raise RequestError(422, "template_size", "模板有超过 500 个候选位置。")

    def _markers(self, key, target, text):
        for match in MARK.finditer(text):
            self.slots[f"{key}:{match[1]}"] = Slot(match[1], target, match[0])

    def fill(self, values):
        for key, value in values.items():
            slot = self.slots[key]
            target = slot.target
            if self.suffix == ".xlsx":
                target.value = target.value.replace(slot.marker, value) if slot.marker else value
                target.data_type = "s"
            elif not slot.marker:
                target.add_run(value)
            else:
                replace_runs(target, slot.marker, value)
        output = BytesIO()
        self.file.save(output)
        return output.getvalue()


def replace_runs(paragraph, marker, value):
    runs = paragraph.runs
    text = "".join(run.text for run in runs)
    for match in reversed(list(re.finditer(re.escape(marker), text))):
        pos = 0
        for run in runs:
            start, end = pos, pos + len(run.text)
            pos = end
            if start < match.end() and end > match.start():
                a, b = max(0, match.start() - start), min(end - start, match.end() - start)
                run.text = run.text[:a] + (value if start <= match.start() else "") + run.text[b:]


def filename(pattern, fields, suffix):
    pieces = []
    for literal, key, spec, conversion in Formatter().parse(pattern):
        pieces.append(literal)
        if key is not None:
            if spec or conversion or key not in fields or not fields[key]:
                raise ValueError("命名规则需要已有的字段")
            pieces.append(fields[key])
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", "".join(pieces)).strip(" .")[:120]
    if not stem:
        raise ValueError("文件名称不能为空")
    if stem.casefold().endswith(suffix):
        stem = stem[: -len(suffix)]
    if re.fullmatch(r"(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", stem.split(".", 1)[0]):
        stem = "_" + stem
    return (stem or "材料") + suffix


def archive(template, filled, attachments):
    output = BytesIO()
    merger = PdfWriter()
    with ZipFile(output, "w", ZIP_DEFLATED) as bundle:
        bundle.writestr("填写结果" + template.suffix, filled)
        for name, content in attachments:
            bundle.writestr("附件/" + name, content)
            if name.lower().endswith(".pdf"):
                reader = PdfReader(BytesIO(content))
                if reader.is_encrypted or len(reader.pages) + len(merger.pages) > 300:
                    raise ValueError("PDF 已加密或合并页数超过 300")
                merger.append(reader)
        if len(merger.pages):
            merged = BytesIO()
            merger.write(merged)
            bundle.writestr("合并材料.pdf", merged.getvalue())
    return output.getvalue()
