"""Split text into passages small enough for the embedding model."""

import re
from dataclasses import dataclass

from app.ingestion.extract import Page

# shortcut: sizes are in characters, kept low enough that ordinary English stays
# under the model's 512 tokens; count real tokens if dense text gets cut off.
MAX_CHARS = 1400
OVERLAP_CHARS = 200


@dataclass(frozen=True)
class Chunk:
    ordinal: int
    page: int | None
    content: str


def _blocks(text: str) -> list[str]:
    """Paragraphs, with headings starting a new block and long ones cut at spaces."""
    blocks: list[str] = []
    for part in re.split(r"\n\s*\n|\n(?=#{1,6} )", text):
        part = part.strip()
        while len(part) > MAX_CHARS:
            cut = part.rfind(" ", MAX_CHARS // 2, MAX_CHARS)
            cut = cut if cut > 0 else MAX_CHARS
            blocks.append(part[:cut].strip())
            part = part[cut:].strip()
        if part:
            blocks.append(part)
    return blocks


def _tail(text: str) -> str:
    """The last words of a passage, repeated at the start of the next one."""
    tail = text[-OVERLAP_CHARS:]
    space = tail.find(" ")
    return tail[space + 1 :] if len(text) > OVERLAP_CHARS and space >= 0 else ""


def chunk_pages(pages: list[Page]) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page in pages:
        current = ""
        for block in _blocks(page.text):
            heading = block.startswith("#")
            if current and (heading or len(current) + len(block) + 2 > MAX_CHARS):
                chunks.append(Chunk(len(chunks), page.number, current))
                overlap = "" if heading else _tail(current)
                current = overlap if len(overlap) + len(block) + 2 <= MAX_CHARS else ""
            current = f"{current}\n\n{block}" if current else block
        if current:
            chunks.append(Chunk(len(chunks), page.number, current))
    return chunks
