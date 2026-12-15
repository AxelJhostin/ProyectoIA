"""Anchor simple aligned numeric tables to the original reading order."""

import re
from dataclasses import dataclass

from pypdf import PageObject
from pypdf.errors import PdfReadError


@dataclass(frozen=True)
class TableRow:
    headers: list[str]
    values: list[str]
    header_start: int
    start: int


def mentions_row(question: str, entity: str) -> bool:
    return bool(re.search(r"(?<!\w)" + re.escape(entity) + r"(?!\w)", question, re.I))


def cells(line: str) -> list[tuple[int, str]]:
    return [
        (part.start(), " ".join(part.group().split()))
        for part in re.finditer(r"\S.*?(?= {3,}|$)", line.rstrip())
    ]


def numeric(row: list[tuple[int, str]]) -> bool:
    return (
        3 <= len(row) <= 12
        and any(c.isalpha() for c in row[0][1])
        and all(re.fullmatch(r"[-+]?\d[\d., /%]*", value) for _, value in row[1:])
    )


def aligned(row: list[tuple[int, str]], positions: list[int]) -> bool:
    return len(row) == len(positions) and all(
        abs(part[0] - pos) <= 2 for part, pos in zip(row, positions, strict=True)
    )


def headers_before(
    lines: list[list[tuple[int, str]]], index: int, positions: list[int]
) -> list[str]:
    previous = lines[index - 1] if index else []
    continuation = []
    if len(previous) == 1 and index >= 2 and previous[0][0] in positions[1:]:
        continuation = previous
        previous = lines[index - 2]
    if not aligned(previous, positions) or numeric(previous):
        return []
    labels = [text for _, text in previous]
    for pos, text in continuation:
        labels[positions.index(pos)] += " " + text
    if len(set(labels)) != len(labels) or not all(any(c.isalpha() for c in s) for s in labels):
        return []
    return labels


def locate_rows(layout: str, original: str) -> list[TableRow]:
    """Accept only runs whose complete text occurs once in the canonical page."""
    lines = [cells(line) for line in layout.splitlines() if line.strip()]
    text = " ".join(original.split())
    result = []
    i = 0
    while i < len(lines):
        if not numeric(lines[i]):
            i += 1
            continue
        first = i
        positions = [pos for pos, _ in lines[i]]
        while i < len(lines) and numeric(lines[i]) and aligned(lines[i], positions):
            i += 1
        headers = headers_before(lines, first, positions)
        if i - first < 2 and not headers:
            continue
        rows = [[value for _, value in line] for line in lines[first:i]]
        sequence = " ".join(" ".join(row) for row in [headers, *rows]).strip()
        start = text.find(sequence)
        if start < 0 or text.find(sequence, start + 1) >= 0:
            continue
        offset = start + len(" ".join(headers)) + int(bool(headers))
        for row in rows:
            result.append(TableRow(headers, row, start, offset))
            offset += len(" ".join(row)) + 1
    return result


def extract_rows(page: PageObject, text: str) -> list[TableRow]:
    if len(re.findall(r"\d+(?:[.,]\d+)?", text)) < 2:
        return []
    try:
        layout = page.extract_text(extraction_mode="layout", layout_mode_space_vertically=False)
    except (PdfReadError, ValueError, KeyError, TypeError, IndexError, ArithmeticError):
        # Layout is optional. Keep the ordinary extraction on unsupported PDFs.
        return []
    return locate_rows(layout, text)
