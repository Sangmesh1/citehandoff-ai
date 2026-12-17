"""Extract ordered, inert text. File bytes never become public assets."""

import hashlib
import re
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from fastapi import UploadFile
from pypdf import PdfReader

from ..api.schemas import FAQ, APIError
from ..config import MAX_FILE_BYTES
from .hybrid import named_price_line

TYPES = {
    ".txt": ("txt", {"text/plain"}),
    ".md": ("markdown", {"text/markdown", "text/x-markdown", "text/plain"}),
    ".markdown": ("markdown", {"text/markdown", "text/x-markdown", "text/plain"}),
    ".pdf": ("pdf", {"application/pdf"}),
}
BINARY = re.compile(rb"[\x00-\x08\x0b\x0e-\x1f\x7f]")
HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+)$")


@dataclass(frozen=True)
class Document:
    kind: str
    digest: str
    passages: list[tuple[str, str]]


MAX_PASSAGE_CHARS = 1200
_PDF_BOUNDARY = re.compile(
    r"^(?:(?:q|question)\s*:|[-*•]|\d+[.)]\s)",
    re.IGNORECASE,
)
_CONDITION_LINE = re.compile(
    r"^(?:exceptions?\b|except\b|unless\b|excluding\b|however\b|only if\b|conditions?\b|does not apply\b)",
    re.IGNORECASE,
)


def _split_passage(body: str, limit: int = MAX_PASSAGE_CHARS) -> list[str]:
    if len(body) <= limit:
        return [body]
    chunks: list[str] = []
    current = ""
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = [line] if len(line) <= limit else re.split(r"(?<=[.!?])\s+", line)
        for part in parts:
            part = part.strip()
            if not part:
                continue
            if len(part) > limit:
                if current:
                    chunks.append(current)
                    current = ""
                start = 0
                length = len(part)
                while length - start > limit:
                    cut = part.rfind(" ", start, start + limit + 1)
                    if cut <= start:
                        cut = start + limit
                    piece = part[start:cut].strip()
                    if piece:
                        chunks.append(piece)
                    start = cut
                    while start < length and part[start] == " ":
                        start += 1
                part = part[start:].strip()
                if not part:
                    continue
            sep = "\n" if current else ""
            if len(current) + len(sep) + len(part) <= limit:
                current = f"{current}{sep}{part}"
            else:
                if current:
                    chunks.append(current)
                current = part
    if current:
        chunks.append(current)
    return chunks


def _is_pdf_heading(line: str) -> bool:
    text = line.strip()
    if not text or "\n" in text or len(text) > 70:
        return False
    if len(text.split()) > 8 or any(ch.isdigit() for ch in text):
        return False
    if text[-1] in ".!?" or ":" in text[:-1]:
        return False
    return not (_PDF_BOUNDARY.match(text) or _CONDITION_LINE.match(text))


def _extract_qa(block: str) -> tuple[str, str] | None:
    match = re.match(
        r"^(?:q|question)\s*:\s*(.+?)\n(?:a|answer)\s*:\s*(.+)$",
        block.strip(),
        re.IGNORECASE | re.DOTALL,
    )
    if not match:
        return None
    question, answer = match.group(1).strip(), match.group(2).strip()
    if not question or not answer or len(question) > 250:
        return None
    return question, answer


def _paragraphs(text: str, markdown: bool) -> list[tuple[str, str]]:
    output = []
    section = "Document"
    paragraph = []
    fence = None

    def flush():
        body = "\n".join(paragraph).strip()
        if body:
            qa = _extract_qa(body)
            target_section, target_body = qa if qa else (section, body)
            for chunk in _split_passage(target_body):
                output.append((target_section, chunk))
        paragraph.clear()

    for line in text.splitlines():
        if markdown:
            marker = line.lstrip()[:3]
            if marker in ("```", "~~~"):
                if fence is None:
                    fence = marker
                elif fence == marker:
                    fence = None
            heading = HEADING.match(line) if not fence else None
            if heading and heading[1].strip():
                flush()
                section = heading[1].strip()
                continue
        elif paragraph and re.match(r"^(?:q|question)\s*:", line.lstrip(), re.IGNORECASE):
            flush()
        if not line.strip() and not fence:
            flush()
        else:
            paragraph.append(line)
    flush()
    return output


def _extract_pdf_page_text(page) -> str:
    try:
        layout = (page.extract_text(extraction_mode="layout") or "").strip()
    except Exception:  # noqa: BLE001 - fall back to plain extraction for unusual PDFs.
        layout = ""
    raw = layout or (page.extract_text() or "").strip()
    if not raw:
        return ""
    lines = [re.sub(r"[ \t]{2,}", " ", line.strip()) for line in raw.splitlines()]
    return "\n".join(lines).strip()


def _pdf_blocks(text: str) -> list[str]:
    blocks: list[str] = []
    current: list[str] = []
    has_price_row = False

    def flush():
        nonlocal has_price_row
        joined = "\n".join(current).strip()
        if joined:
            blocks.append(joined)
        current.clear()
        has_price_row = False

    for line in text.splitlines():
        if not line:
            flush()
            continue
        price_row = not _CONDITION_LINE.match(line) and named_price_line(line)
        if current:
            prev = current[-1]
            in_qa = bool(re.match(r"^(?:q|question)\s*:", current[0], re.IGNORECASE))
            is_qa_start = bool(re.match(r"^(?:q|question)\s*:", line, re.IGNORECASE))
            if is_qa_start or (
                not in_qa
                and (
                    _PDF_BOUNDARY.match(line)
                    or (has_price_row and price_row)
                    or (_is_pdf_heading(prev) and not _PDF_BOUNDARY.match(line))
                    or (prev.endswith((".", "!", "?")) and _is_pdf_heading(line))
                )
            ):
                flush()
        current.append(line)
        has_price_row = has_price_row or price_row
    flush()
    return blocks


def _pdf(data: bytes) -> list[tuple[str, str]]:
    if not data.startswith(b"%PDF-"):
        raise APIError(415, "type_mismatch", "The file does not match its PDF type.", "file")
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("Encrypted PDF")
        passages = []
        for number, page in enumerate(reader.pages, start=1):
            text = _extract_pdf_page_text(page)
            if not text:
                continue
            blocks = _pdf_blocks(text)
            section = f"Page {number}"
            pending_heading: str | None = None
            for index, block in enumerate(blocks):
                has_next = index + 1 < len(blocks)
                if has_next and _is_pdf_heading(block):
                    pending_heading = block.rstrip(":").strip()
                    continue
                target_section = (
                    f"Page {number} · {pending_heading}" if pending_heading else section
                )
                qa = _extract_qa(block)
                if qa:
                    target_section, block = qa
                for chunk in _split_passage(block):
                    passages.append((target_section, chunk))
            if pending_heading and not any(
                s == f"Page {number} · {pending_heading}" for s, _ in passages
            ):
                passages.append((section, pending_heading))
        return passages
    except Exception:  # noqa: BLE001 - damaged PDFs can raise errors outside pypdf's hierarchy.
        raise APIError(
            422, "unreadable_pdf", "Choose a readable, unencrypted PDF.", "file"
        ) from None


def extract(file: UploadFile) -> Document:
    data = file.file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise APIError(413, "file_too_large", "Choose a file up to 5 MiB.", "file")
    suffix = Path(file.filename or "").suffix.lower()
    media = (file.content_type or "").partition(";")[0].strip().lower()
    if suffix not in TYPES or media not in TYPES[suffix][1] | {"", "application/octet-stream"}:
        raise APIError(415, "unsupported_file", "Choose a TXT, Markdown or text PDF file.", "file")
    if not data:
        raise APIError(422, "empty_file", "The file is empty.", "file")

    kind = TYPES[suffix][0]
    if kind == "pdf":
        passages = _pdf(data)
    else:
        if data.startswith((b"%PDF-", b"\x7fELF", b"PK\x03\x04")) or BINARY.search(data):
            raise APIError(415, "binary_file", "Choose a UTF-8 text document.", "file")
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise APIError(
                422, "invalid_utf8", "Save the text as UTF-8 and try again.", "file"
            ) from None
        passages = _paragraphs(text, kind == "markdown")
    if not passages:
        raise APIError(
            422, "no_text", "No readable text found. Scanned images need OCR first.", "file"
        )
    return Document(kind, hashlib.sha256(data).hexdigest(), passages)


def extract_faq(faq: FAQ) -> Document:
    raw = (faq.question + "\x00" + faq.answer).encode()
    if BINARY.search(faq.question.encode()) or BINARY.search(faq.answer.encode()):
        raise APIError(422, "invalid_text", "Use plain text for the question and answer.")
    return Document("faq", hashlib.sha256(raw).hexdigest(), [(faq.question, faq.answer)])
