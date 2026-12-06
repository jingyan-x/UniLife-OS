"""Bounded local readers and opt-in model transcription of user-selected files."""

from io import BytesIO
from pathlib import Path
from uuid import UUID
from zipfile import BadZipFile, ZipFile

from pydantic import BaseModel
from pydantic_ai import BinaryContent
from pypdf import PdfReader

from ..agents.harness import RequestError

MAX_BYTES = 20 * 1024 * 1024
MEDIA = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".zip": "application/zip",
    ".webp": "image/webp",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def validate_upload(name, data):
    ext = Path(name).suffix.lower()
    if ext not in MEDIA:
        raise RequestError(415, "unsupported_media", "支持 PDF、Office 文档、TXT、CSV、ZIP、PNG、JPEG 或 WebP。")
    if not data or len(data) > MAX_BYTES:
        raise RequestError(413, "invalid_size", "文件为空或超过 20 MiB。")
    if ext in (".docx", ".xlsx", ".zip"):
        try:
            with ZipFile(BytesIO(data)) as archive:
                files = archive.infolist()
                target = "word/document.xml" if ext == ".docx" else "xl/workbook.xml"
                if (
                    len(files) > 2000
                    or sum(f.file_size for f in files) > 64 * 1024**2
                    or (ext != ".zip" and target not in archive.namelist())
                ):
                    raise ValueError
        except (BadZipFile, ValueError):
            raise RequestError(415, "invalid_document", "文档或压缩包结构无效或过大。") from None
    elif ext == ".webp" and not (data.startswith(b"RIFF") and data[8:12] == b"WEBP"):
        raise RequestError(415, "invalid_document", "无法识别 WebP。")
    elif ext == ".pdf" and not data.startswith(b"%PDF-"):
        raise RequestError(415, "invalid_document", "无法识别 PDF。")
    elif ext == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise RequestError(415, "invalid_document", "无法识别 PNG。")
    elif ext in (".jpeg", ".jpg") and not data.startswith(b"\xff\xd8"):
        raise RequestError(415, "invalid_document", "无法识别 JPEG。")
    return MEDIA[ext]


def uploaded(store, key: UUID):
    row = store.get("upload", key)
    return row, (store.root / "uploads" / str(key)).read_bytes()


class Transcript(BaseModel):
    text: str


async def read_text(deps, key):
    if key not in deps.transcripts:
        deps.transcripts[key] = await _read_content(deps, key)
    return deps.transcripts[key]


async def _read_content(deps, key):
    row, data = uploaded(deps.store, key)
    mime = row["media_type"]
    if mime in ("text/plain", "text/csv"):
        return data.decode("utf-8-sig")
    if mime.startswith("image/"):
        result = await deps.infer(
            deps.models.fast,
            Transcript,
            "逐字转写用户选择的图片。",
            [BinaryContent(data=data, media_type=mime)],
        )
        return result.text
    if mime == "application/pdf":
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted or len(reader.pages) > 60:
            raise RequestError(422, "invalid_document", "请选择已解密、60 页以内的 PDF。")
        parts = []
        for i, page in enumerate(reader.pages):
            text = page.extract_text()
            if not text or not text.strip():
                from contextlib import closing

                import pypdfium2 as pdfium

                with closing(pdfium.PdfDocument(data)) as doc, closing(doc[i]) as scanned:
                    scale = min(2, 1600 / max(scanned.get_size()))
                    with closing(scanned.render(scale=scale)) as bitmap:
                        out = BytesIO()
                        bitmap.to_pil().save(out, format="PNG")
                result = await deps.infer(
                    deps.models.fast,
                    Transcript,
                    "仅转写扫描页可见文本。",
                    [BinaryContent(data=out.getvalue(), media_type="image/png")],
                )
                text = result.text
            parts.append(text)
        return "\n".join(parts)
    if mime == MEDIA[".docx"]:
        from docx import Document

        doc = Document(BytesIO(data))
        parts = [p.text for p in doc.paragraphs]
        parts.extend(
            " | ".join(cell.text for cell in row.cells) for table in doc.tables for row in table.rows
        )
        return "\n".join(parts)
    if mime == MEDIA[".xlsx"]:
        from openpyxl import load_workbook

        book = load_workbook(BytesIO(data), read_only=True, data_only=True, keep_links=False)
        try:
            rows = []
            for sheet in book.worksheets:
                if not sheet.max_row or not sheet.max_column or sheet.max_row * sheet.max_column > 50000:
                    raise RequestError(422, "document_size", "工作表范围无效或超过 5 万个单元格。")
                rows.extend(" | ".join(str(v) for v in row if v is not None) for row in sheet.values)
            return "\n".join(rows)
        finally:
            book.close()
    raise RequestError(415, "unsupported_source", "无法读取此文件格式。")
