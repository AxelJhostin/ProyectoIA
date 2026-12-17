"""Deterministic segments located in an extracted physical page."""

import re
from dataclasses import dataclass

from consulta_documental.documentos.provenance import PageProjection

MAX_CHARS = 1000
MAX_FRAGMENTS = 2000
WHITESPACE = re.compile(r"\s")
NON_WHITESPACE = re.compile(r"\S")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[¿¡«“A-ZÁÉÍÓÚÜÑ])")
PROJECTED_PREFIX = "prose:"


@dataclass(frozen=True)
class Fragment:
    ordinal: int
    block_id: str
    page_number: int
    start_offset: int
    end_offset: int
    text: str


def table_text(row: dict) -> str:
    values, headers = row["values"], row["headers"]
    if not headers:
        return values[0] + "\n" + " ".join(values[1:])
    fields = zip(headers, values, strict=True)
    return values[0] + "\n" + "; ".join(f"{name}: {value}" for name, value in fields)


def index_fragments(pages: list[dict], compact: bool) -> list[Fragment]:
    fragments = index_prose(pages, compact)
    for page in pages:
        for index, row in enumerate(page.get("rows", [])):
            text = table_text(row)
            if len(text) > MAX_CHARS or len(fragments) >= MAX_FRAGMENTS:
                continue
            start = row["start"]
            fragments.append(
                Fragment(
                    len(fragments) + 1,
                    f"table:{index}",
                    page["number"],
                    start,
                    start + len(" ".join(row["values"])),
                    text,
                )
            )
    return fragments


def dispersed_words(blocks: list[dict]) -> bool:
    """pypdf can emit blank-line separators between consecutive words."""
    if len(blocks) < 8:
        return False
    short = sum(len(block["text"].split(maxsplit=3)) <= 3 for block in blocks)
    return short * 2 >= len(blocks)


def index_prose(pages: list[dict], compact: bool) -> list[Fragment]:
    prepared = []
    for page in pages:
        blocks = page["blocks"]
        if blocks and (compact or dispersed_words(blocks)):
            blocks = [
                {
                    "id": f"{PROJECTED_PREFIX}{page['number']}",
                    "start_offset": 0,
                    "text": PageProjection(blocks).text,
                }
            ]
        prepared.append({"number": page["number"], "blocks": blocks})
    return segment(prepared, sentence_boundaries=True)


def segment_compact_pages(pages: list[dict]) -> list[Fragment]:
    return segment(
        [
            {
                "number": page["number"],
                "blocks": [
                    {
                        "id": blocks[0]["id"],
                        "start_offset": 0,
                        "text": " ".join(
                            word for block in blocks for word in block["text"].split()
                        ),
                    }
                ],
            }
            for page in pages
            if (blocks := page["blocks"])
        ]
    )


def segment(
    pages: list[dict], max_chars: int = MAX_CHARS, *, sentence_boundaries: bool = False
) -> list[Fragment]:
    if max_chars < 1:
        raise ValueError("El límite del fragmento debe ser positivo.")
    fragments = []
    for page in pages:
        for block in page["blocks"]:
            text = block["text"]
            source_start = block["start_offset"]
            start = 0
            while match := NON_WHITESPACE.search(text, start):
                start = match.start()
                end = min(start + max_chars, len(text))
                if sentence_boundaries and end < len(text):
                    ends = [mark.start() for mark in SENTENCE_END.finditer(text, start, end)]
                    if ends and ends[-1] >= start + max_chars // 2:
                        end = ends[-1]
                if end < len(text) and not text[end].isspace():
                    last_space = max(
                        (match.start() for match in WHITESPACE.finditer(text, start, end)),
                        default=start,
                    )
                    if last_space > start:
                        end = last_space
                content = text[start:end].rstrip()
                offset = source_start + start
                fragments.append(
                    Fragment(
                        len(fragments) + 1,
                        block["id"],
                        page["number"],
                        offset,
                        offset + len(content),
                        content,
                    )
                )
                if len(fragments) > MAX_FRAGMENTS:
                    raise ValueError(
                        f"El documento supera el límite de {MAX_FRAGMENTS} fragmentos."
                    )
                start = end
    return fragments
