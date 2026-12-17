"""Anchor simple aligned numeric tables to the original reading order."""

import re
from dataclasses import dataclass
from unicodedata import combining, normalize

from pypdf import PageObject
from pypdf.errors import PdfReadError


@dataclass(frozen=True)
class TableRow:
    headers: list[str]
    values: list[str]
    header_start: int
    start: int
    title: str = ""
    title_start: int = 0
    group_size: int = 0


def mentions_row(question: str, entity: str) -> bool:
    return bool(re.search(r"(?<!\w)" + re.escape(entity) + r"(?!\w)", question, re.I))


def terms(text: str) -> str:
    decomposed = normalize("NFKD", text.casefold())
    plain = "".join(char for char in decomposed if not combining(char))
    return " ".join(re.findall(r"\w+|/|%", plain))


TABLE_REFERENCE = re.compile(r"\b(?:tabla|fila|columna)\b", re.I)
MEASUREMENT_QUESTION = re.compile(r"\b(?:cu[aá]l(?:es)?|cu[aá]nt\w*|qu[eé]|dame|indica)\b", re.I)
COLUMN_ALIASES = {
    "req / s": ("solicitudes por segundo", "peticiones por segundo"),
    "media": ("promedio",),
}
UNIT_ALIASES = {"segundos": "s", "milisegundos": "ms", "minutos": "min"}


def measurement_request(question: str) -> str:
    # A trailing citation instruction may name columns outside the question.
    return re.split(r"(?<=[?.])\s*(?=(?:cita|incluye)\b)", question, maxsplit=1, flags=re.I)[0]


def matching_columns(request: str, headers: list[str]) -> set[str]:
    result = set()
    for header in headers:
        label, _, unit = header.partition("(")
        name = terms(label)
        labels = (name, *COLUMN_ALIASES.get(name, ()))
        if not any(mentions_row(request, alias) for alias in labels if alias):
            continue
        # An explicit unit after a metric must agree with its header. No conversion here.
        unit = terms(unit)
        requested_unit = re.search(
            rf"\b(?:{'|'.join(map(re.escape, labels))})\s+(?:en\s+)?"
            r"(ms|s|us|min|segundos|milisegundos|minutos|kpa|pa|bar|psi|l / s|m3 / s)\b",
            request,
        )
        if not requested_unit or UNIT_ALIASES.get(requested_unit[1], requested_unit[1]) == unit:
            result.add(header)
    return result


def requested_columns(question: str, row: dict) -> set[str]:
    request = measurement_request(question)
    request = re.sub(re.escape(row["values"][0]), " ", request, flags=re.I)
    # Each separately asked quantity must be identifiable before an answer can be complete.
    clauses = re.split(r"\by (?=(?:que|cual|cuantas?|cuantos?)\b)", terms(request))
    groups = [matching_columns(clause, row["headers"][1:]) for clause in clauses]
    return set().union(*groups) if all(groups) else set()


def clauses_for_row(question: str, entity: str, entities: set[str]) -> str:
    parts = re.split(
        r"\s+y\s+(?=(?:qu[eé]|cu[aá]l(?:es)?|cu[aá]nt[oa]s?)\b)",
        measurement_request(question),
        flags=re.I,
    )
    subjects = [{name for name in entities if mentions_row(part, name)} for part in parts]
    if len(parts) > 1 and all(subjects) and len(set.union(*subjects)) > 1:
        return " ".join(
            part for part, names in zip(parts, subjects, strict=True) if entity in names
        )
    return question


def table_operation(question: str) -> str | None:
    request = terms(measurement_request(question))
    if re.search(r"\b(?:en total|suma)\b", request):
        return "suma"
    if re.search(r"\bmayor\s+\w+\b|\bvalor maximo\b", request):
        return "máximo"
    if re.search(r"\bmenor\s+\w+\b|\bvalor minimo\b", request):
        return "mínimo"
    return None


def requests_measurement(question: str, row: dict) -> bool:
    return mentions_row(question, row["values"][0]) and bool(
        TABLE_REFERENCE.search(measurement_request(question))
        or (MEASUREMENT_QUESTION.search(question) and requested_columns(question, row))
    )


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
        # Match the heading immediately above the column labels in both extractions.
        previous = first - 2
        if first and len(lines[first - 1]) == 1 and (lines[first - 1][0][0] in positions[1:]):
            previous -= 1
        title = ""
        if headers and previous >= 0 and len(lines[previous]) == 1:
            candidate = lines[previous][0][1]
            if len(candidate) < 100 and text[:start].endswith(candidate + " "):
                title = candidate
        for row in rows:
            result.append(
                TableRow(
                    headers,
                    row,
                    start,
                    offset,
                    title,
                    start - len(title) - int(bool(title)),
                    len(rows),
                )
            )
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
