"""Deterministic segments located in an extracted physical page."""

import re
from dataclasses import dataclass

MAX_CHARS = 1000
MAX_FRAGMENTS = 2000
WHITESPACE = re.compile(r"\s")
NON_WHITESPACE = re.compile(r"\S")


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
    fragments = segment_compact_pages(pages) if compact else segment(pages)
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


def segment(pages: list[dict], max_chars: int = MAX_CHARS) -> list[Fragment]:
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
