"""Turn an uploaded file into text. The file's content decides its type, never its name."""

import io
import zipfile
from dataclasses import dataclass

from docx import Document as WordDocument
from pypdf import PdfReader

MAX_BYTES = 10 * 1024 * 1024
MAX_PAGES = 300
MAX_CHARACTERS = 2_000_000
# A small .docx can expand to gigabytes.
MAX_UNZIPPED_BYTES = 60 * 1024 * 1024

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
TEXT = "text/plain"


class UnreadableFile(Exception):
    """The message is safe to show to the person who uploaded the file."""


@dataclass(frozen=True)
class Page:
    number: int | None
    text: str


def media_type(data: bytes) -> str:
    if data.startswith(b"%PDF-"):
        return PDF
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if "word/document.xml" in archive.namelist():
                    return DOCX
        except zipfile.BadZipFile:
            pass
        raise UnreadableFile("Only PDF, Word (.docx), text and Markdown files are accepted")
    try:
        if "\x00" not in data.decode("utf-8"):
            return TEXT
    except UnicodeDecodeError:
        pass
    raise UnreadableFile("Only PDF, Word (.docx), text and Markdown files are accepted")


def _pdf(data: bytes) -> list[Page]:
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise UnreadableFile("Password-protected PDFs cannot be read")
    if len(reader.pages) > MAX_PAGES:
        raise UnreadableFile(f"The file has more than {MAX_PAGES} pages")
    return [Page(n, page.extract_text() or "") for n, page in enumerate(reader.pages, 1)]


def _docx(data: bytes) -> list[Page]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if sum(item.file_size for item in archive.infolist()) > MAX_UNZIPPED_BYTES:
            raise UnreadableFile("The Word file is too large once unpacked")
    document = WordDocument(io.BytesIO(data))
    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        parts += [" | ".join(cell.text for cell in row.cells) for row in table.rows]
    return [Page(None, "\n\n".join(parts))]


def extract(data: bytes) -> list[Page]:
    # shortcut: parsing has size and page limits but no time limit; run it in a
    # separate process with a timeout before accepting files from untrusted people.
    kind = media_type(data)
    try:
        if kind == PDF:
            pages = _pdf(data)
        elif kind == DOCX:
            pages = _docx(data)
        else:
            pages = [Page(None, data.decode("utf-8-sig"))]
    except UnreadableFile:
        raise
    except Exception as error:  # parsers raise many unrelated types on broken input
        raise UnreadableFile("The file is damaged or cannot be read") from error

    # PostgreSQL text cannot hold NUL, which some PDFs produce.
    pages = [Page(page.number, page.text.replace("\x00", "").strip()) for page in pages]
    pages = [page for page in pages if page.text]
    if not pages:
        raise UnreadableFile("No text was found. Scanned images are not supported")
    if sum(len(page.text) for page in pages) > MAX_CHARACTERS:
        raise UnreadableFile("The file contains too much text")
    return pages
