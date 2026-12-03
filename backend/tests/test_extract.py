import io
import zipfile

import pytest
from files import docx, pdf

from app.ingestion import extract as extraction
from app.ingestion.chunk import MAX_CHARS, chunk_pages
from app.ingestion.extract import DOCX, PDF, TEXT, Page, UnreadableFile, extract, media_type


def zipped(**members: bytes) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name.replace("__", "/"), data)
    return buffer.getvalue()


def test_type_comes_from_the_content():
    assert media_type(pdf("x")) == PDF
    assert media_type(docx("x")) == DOCX
    assert media_type("héllo".encode()) == TEXT


@pytest.mark.parametrize(
    "data",
    [b"\x89PNG\r\n\x1a\n\x00", b"MZ\x00\x00", b"\xff\xfe\x00a", zipped(readme=b"x"), b"PK\x03\x04"],
    ids=["png", "program", "utf16", "plain-zip", "broken-zip"],
)
def test_other_types_are_refused(data):
    with pytest.raises(UnreadableFile, match="Only PDF"):
        media_type(data)


def test_reads_pdf_pages_word_and_text():
    assert extract(pdf("Office opens", "Office closes")) == [
        Page(1, "Office opens"),
        Page(2, "Office closes"),
    ]
    assert extract(docx("First", "Second")) == [Page(None, "First\n\nSecond")]
    assert extract(b"\xef\xbb\xbf# Title\n") == [Page(None, "# Title")]


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"%PDF-1.4\ngarbage", "damaged|No text"),
        (pdf(""), "No text"),
        (b"   \n  ", "No text"),
    ],
)
def test_unreadable_files_give_a_safe_message(data, message):
    with pytest.raises(UnreadableFile, match=message):
        extract(data)


def test_a_word_file_that_unpacks_too_large_is_refused(monkeypatch):
    monkeypatch.setattr(extraction, "MAX_UNZIPPED_BYTES", 1000)
    bomb = zipped(word__document=b"x", **{"word__document.xml": b"0" * 5000})
    with pytest.raises(UnreadableFile, match="too large"):
        extract(bomb)


def test_limits_on_pages_and_text(monkeypatch):
    monkeypatch.setattr(extraction, "MAX_PAGES", 1)
    with pytest.raises(UnreadableFile, match="pages"):
        extract(pdf("a", "b"))
    monkeypatch.setattr(extraction, "MAX_CHARACTERS", 3)
    with pytest.raises(UnreadableFile, match="too much"):
        extract(b"abcd")


def test_chunks_are_bounded_ordered_and_lose_nothing():
    words = [f"word{n}" for n in range(1500)]
    paragraphs = [" ".join(words[i : i + 60]) for i in range(0, 900, 60)]
    pages = [Page(1, "\n\n".join(paragraphs)), Page(2, " ".join(words[900:]))]
    chunks = chunk_pages(pages)
    assert [c.ordinal for c in chunks] == list(range(len(chunks)))
    assert all(0 < len(c.content) <= MAX_CHARS for c in chunks)
    assert {w for c in chunks for w in c.content.split()} == set(words)
    assert chunks[0].page == 1 and chunks[-1].page == 2
    first, second = chunks[0].content.split(), chunks[1].content.split()
    assert second[0] in first, "passages overlap"


def test_a_heading_starts_a_new_passage():
    chunks = chunk_pages([Page(None, "# Leave\nTen days.\n# Travel\nBy train.")])
    assert [c.content for c in chunks] == ["# Leave\nTen days.", "# Travel\nBy train."]


def test_text_without_spaces_is_still_cut():
    chunks = chunk_pages([Page(None, "x" * (MAX_CHARS * 2 + 5))])
    assert all(len(c.content) <= MAX_CHARS for c in chunks)
    assert sum(c.content.count("x") for c in chunks) >= MAX_CHARS * 2 + 5
