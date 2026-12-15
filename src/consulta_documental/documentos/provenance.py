"""Resolve compact page text against immutable extracted blocks."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class SourceRange:
    bloque_id: str
    inicio: int
    fin: int
    texto: str


@dataclass(frozen=True)
class Word:
    block: int
    compact_start: int
    original_start: int
    length: int


class PageProjection:
    def __init__(self, blocks: list[dict]) -> None:
        self.blocks = blocks
        self.words = []
        parts = []
        cursor = 0
        for index, block in enumerate(blocks):
            for match in re.finditer(r"\S+", block["text"]):
                word = match.group()
                self.words.append(Word(index, cursor, match.start(), len(word)))
                parts.append(word)
                cursor += len(word) + 1
        self.text = " ".join(parts)

    def ranges(self, start: int, end: int) -> list[SourceRange]:
        if not 0 <= start < end <= len(self.text):
            raise ValueError("El rango normalizado queda fuera de la página.")

        intervals = {}
        for word in self.words:
            left = max(start, word.compact_start)
            right = min(end, word.compact_start + word.length)
            if left >= right:
                continue
            relative = word.original_start - word.compact_start
            first, _ = intervals.get(word.block, (left + relative, 0))
            intervals[word.block] = first, right + relative

        ranges = []
        for index, (left, right) in intervals.items():
            block = self.blocks[index]
            base = block["start_offset"]
            ranges.append(
                SourceRange(block["id"], base + left, base + right, block["text"][left:right])
            )
        if not ranges:
            raise ValueError("El rango normalizado no contiene texto de origen.")
        return ranges
