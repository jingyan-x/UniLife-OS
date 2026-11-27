"""Local PDF reading and user-initiated OCR for submission requirements."""
from __future__ import annotations

from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from io import BytesIO
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from unicodedata import normalize

import pypdfium2 as pdfium
from PIL import Image, ImageOps, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_REQUIREMENT_CHARS = 6000
MAX_REQUIREMENT_MB = 15
MAX_SOURCE_PAGES = 12
MAX_OCR_PAGES = 6
MAX_PRIVACY_PAGES = 100

_NAME_FIELD = re.compile(r"(?:姓[^\S\r\n]*名|student name)[^\S\r\n]*[:：][^\S\r\n]*(?:[\u3400-\u9fff·]{2,8}|[A-Z][A-Za-z' -]{1,35})", re.IGNORECASE)
_ID_FIELD = re.compile(r"(?:学[^\S\r\n]*号|student\s*(?:id|number))[^\S\r\n]*[:：][^\S\r\n]*[A-Z]{0,3}[0-9]{5,24}(?![0-9])", re.IGNORECASE)
_HAN_TOKEN_SPACING = re.compile(r"(?<=[\u3400-\u9fff])[ \t]+(?=[\u3400-\u9fff])")

_WINDOWS_OCR = r'''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Storage.FileAccessMode, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
function Get-WinRtResult($operation, [Type]$resultType) {
    $task = $asTask.MakeGenericMethod($resultType).Invoke($null, @($operation))
    $task.Wait(-1) | Out-Null
    return $task.Result
}
$chinese = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages |
    Where-Object LanguageTag -Like 'zh-*' | Select-Object -First 1
if ($chinese) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($chinese) }
else { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if (-not $engine) { exit 12 }
$file = Get-WinRtResult ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:UNILIFE_SUBMISSION_OCR_IMAGE)) ([Windows.Storage.StorageFile])
$stream = Get-WinRtResult ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime])
$decoder = Get-WinRtResult ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Get-WinRtResult ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$result = Get-WinRtResult ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult, Windows.Media.Ocr, ContentType=WindowsRuntime])
$result.Lines | ForEach-Object { [Console]::WriteLine($_.Text) }
'''


@dataclass(frozen=True)
class RequirementText:
    text: str
    text_pages: int = 0
    ocr_pages: int = 0
    notices: tuple[str, ...] = ()


def open_pdf(content: bytes | memoryview) -> PdfReader:
    try:
        reader = PdfReader(BytesIO(content), strict=False)
        if reader.is_encrypted:
            raise ValueError("PDF 已加密，请提供可直接打开的版本。")
        return reader
    except (PdfReadError, OSError, RecursionError) as exc:
        raise ValueError("无法读取 PDF，请重新导出。") from exc


@dataclass(frozen=True)
class IdentityTerms:
    names: tuple[str, ...] = ()
    student_ids: tuple[str, ...] = ()


def identify_leaks(text: str, terms: IdentityTerms, *, labeled_fields: bool = True) -> tuple[list[str], list[str]]:
    text = normalize("NFKC", text)
    compact = _compact(text)
    definite = []
    possible = []
    if any(_compact(name) in compact for name in terms.names if len(_compact(name)) >= 2):
        definite.append("指定姓名")
    if any(re.search(rf"(?<!\d){re.escape(_compact(student_id))}(?!\d)", compact)
           for student_id in terms.student_ids if len(_compact(student_id)) >= 4):
        definite.append("指定学号")
    if labeled_fields and _NAME_FIELD.search(text):
        possible.append("疑似姓名字段")
    if labeled_fields and _ID_FIELD.search(text):
        possible.append("疑似学号字段")
    return definite, possible


def _compact(text: str) -> str:
    return "".join(character for character in normalize("NFKC", text).casefold()
                   if not character.isspace() and character not in "\u200b\ufeff")


def inspect_pdf_identity(reader: PdfReader, terms: IdentityTerms) -> tuple[list[str], list[str], list[str]]:
    definite, possible, unchecked = [], [], []
    metadata = reader.metadata or {}
    author = str(metadata.get("/Author") or "").strip()
    for field in ("/Author", "/Creator", "/Title", "/Subject", "/Keywords"):
        found, hinted = identify_leaks(str(metadata.get(field) or ""), terms)
        definite.extend(f"元数据 {field} 含{mark}" for mark in found)
        possible.extend(f"元数据 {field} 含{mark}" for mark in hinted)
    if author and not any("/Author" in item for item in definite):
        possible.append("PDF 含作者元数据，请检查是否包含身份信息")
    unread = []
    for index, page in enumerate(reader.pages[:MAX_PRIVACY_PAGES], 1):
        try:
            text = (page.extract_text() or "").strip()
        except (PdfReadError, ValueError, KeyError, RecursionError):
            text = ""
        if not text:
            unread.append(index)
            continue
        found, hinted = identify_leaks(text, terms)
        definite.extend(f"第 {index} 页含{mark}" for mark in found)
        possible.extend(f"第 {index} 页含{mark}" for mark in hinted)
    if unread:
        unchecked.append("这些页缺少可读文本：" + "、".join(map(str, unread[:8])) + (" 等" if len(unread) > 8 else ""))
    if len(reader.pages) > MAX_PRIVACY_PAGES:
        unchecked.append(f"正文文本检查覆盖前 {MAX_PRIVACY_PAGES} 页")
    return definite, possible, unchecked


def _local_ocr(jpeg: bytes) -> str:
    command = shutil.which("powershell.exe") if os.name == "nt" else None
    if command is None:
        raise ValueError("这台设备没有可用的 Windows OCR，可改用已配置的视觉模型。")
    with tempfile.TemporaryDirectory(prefix="unilife-ocr-") as folder:
        source = Path(folder, "input.jpg")
        source.write_bytes(jpeg)
        try:
            result = subprocess.run([command, "-NoProfile", "-NonInteractive", "-Command", _WINDOWS_OCR],
                                    env={**os.environ, "UNILIFE_SUBMISSION_OCR_IMAGE": str(source)},
                                    capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=25)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError("Windows OCR 未能完成识别。可裁小截图重试。") from exc
    if result.returncode != 0:
        raise ValueError("Windows OCR 无法读取图片，请确认已安装对应语言的光学字符识别功能。")
    return _HAN_TOKEN_SPACING.sub("", result.stdout.decode("utf-8", errors="replace")).strip()


def _jpeg(image: Image.Image) -> bytes:
    image.thumbnail((2300, 3000))
    rgb = image.convert("RGBA")
    white = Image.new("RGB", rgb.size, "white")
    white.paste(rgb, mask=rgb.getchannel("A"))
    stream = BytesIO()
    white.save(stream, "JPEG", quality=92)
    return stream.getvalue()


def extract_requirements(name: str, content: bytes, ocr: Callable[[bytes], str] | None = None) -> RequirementText:
    """Read PDF text and use OCR for screenshots or pages without a text layer."""
    if not 0 < len(content) <= MAX_REQUIREMENT_MB * 1024 * 1024:
        raise ValueError(f"请上传 {MAX_REQUIREMENT_MB} MB 以内的要求截图或 PDF。")
    recognize = ocr or _local_ocr
    suffix = Path(name).suffix.lower()
    if suffix == ".pdf":
        text = _read_requirement_pdf(content, recognize)
    elif suffix in {".png", ".jpg", ".jpeg", ".webp"}:
        try:
            with Image.open(BytesIO(content), formats=("PNG", "JPEG", "WEBP")) as image:
                if image.width * image.height > 25_000_000:
                    raise ValueError("截图像素过大，请裁剪到提交要求区域。")
                prepared = _jpeg(ImageOps.exif_transpose(image))
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
            raise ValueError("无法读取图片，请上传清晰的 PNG、JPEG 或 WebP。") from exc
        text = RequirementText(recognize(prepared).strip(), ocr_pages=1)
    else:
        raise ValueError("要求原件支持 PNG、JPG、JPEG、WebP 或 PDF。")

    if not text.text.strip():
        raise ValueError(text.notices[0] if text.notices else "没有提取到文字，请尝试使用更清晰的原件。")
    if len(text.text) > MAX_REQUIREMENT_CHARS:
        return RequirementText(text.text[:MAX_REQUIREMENT_CHARS], text.text_pages, text.ocr_pages,
                               (*text.notices, f"文本超过 {MAX_REQUIREMENT_CHARS} 字，已保留开头。可以裁取提交要求所在页。"))
    return text


def _read_requirement_pdf(content: bytes, recognize: Callable[[bytes], str]) -> RequirementText:
    reader = open_pdf(content)
    try:
        page_count = len(reader.pages)
    except (PdfReadError, RecursionError) as exc:
        raise ValueError("无法读取 PDF 页数，请重新导出。") from exc
    notices = [f"文件共 {page_count} 页，本次读取前 {MAX_SOURCE_PAGES} 页。"] if page_count > MAX_SOURCE_PAGES else []
    text_pages = ocr_pages = ocr_attempts = 0
    chunks = []
    render = None
    try:
        for index, page in enumerate(reader.pages[:MAX_SOURCE_PAGES]):
            try:
                text = (page.extract_text() or "").strip()
            except (PdfReadError, ValueError, KeyError, RecursionError):
                text = ""
            if sum(character.isalnum() for character in text) >= 16:
                text_pages += 1
            elif ocr_attempts < MAX_OCR_PAGES:
                ocr_attempts += 1
                try:
                    if render is None:
                        render = pdfium.PdfDocument(content)
                    with closing(render[index]) as rendered_page:
                        scale = min(2.5, 2800 / max(rendered_page.get_size()))
                        with closing(rendered_page.render(scale=scale)) as bitmap:
                            text = recognize(_jpeg(bitmap.to_pil())).strip()
                    ocr_pages += bool(text)
                except (pdfium.PdfiumError, ValueError, IndexError) as exc:
                    notices.append(f"第 {index + 1} 页的扫描文字未能读取。{exc}" if isinstance(exc, ValueError) else
                                   f"第 {index + 1} 页无法渲染。")
            else:
                notices.append(f"第 {index + 1} 页超出扫描识别页数上限。")
            if text:
                chunks.append(text)
    finally:
        if render is not None:
            render.close()
    return RequirementText("\n\n".join(chunks), text_pages, ocr_pages, tuple(notices))
