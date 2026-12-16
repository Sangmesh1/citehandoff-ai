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


def _paragraphs(text: str, markdown: bool) -> list[tuple[str, str]]:
    output = []
    section = "Document"
    paragraph = []
    fence = None

    def flush():
        body = "\n".join(paragraph).strip()
        if body:
            output.append((section, body))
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
        if not line.strip() and not fence:
            flush()
        else:
            paragraph.append(line)
    flush()
    return output


def _pdf(data: bytes) -> list[tuple[str, str]]:
    if not data.startswith(b"%PDF-"):
        raise APIError(415, "type_mismatch", "The file does not match its PDF type.", "file")
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("Encrypted PDF")
        passages = []
        for number, page in enumerate(reader.pages, start=1):
            text = page.extract_text().strip()
            if text:
                passages.append((f"Page {number}", text))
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
