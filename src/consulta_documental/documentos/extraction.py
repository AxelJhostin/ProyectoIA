"""Extract page text and derive two views from the same ordered blocks."""

import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from consulta_documental.documentos.tables import TableRow, extract_rows


class InvalidPdf(ValueError):
    """The document cannot be used by the text extractor."""


@dataclass(frozen=True)
class Block:
    id: str
    page_number: int
    start_offset: int
    end_offset: int
    text: str


@dataclass(frozen=True)
class Page:
    number: int
    has_text: bool
    blocks: list[Block]
    rows: list[TableRow] = field(default_factory=list)


def extract_pages(path: Path, revision: str, max_pages: int) -> list[Page]:
    try:
        with path.open("rb") as source:
            reader = PdfReader(source, strict=True)
            if reader.is_encrypted:
                raise InvalidPdf("El PDF está cifrado. Exporta una copia sin contraseña.")
            if len(reader.pages) > max_pages:
                raise InvalidPdf(f"El PDF supera el límite de {max_pages} páginas.")
            pages = []
            for number, page in enumerate(reader.pages, 1):
                text = page.extract_text() or ""
                parsed = page_blocks(text, revision, number)
                pages.append(replace(parsed, rows=extract_rows(page, text)))
    except InvalidPdf:
        raise
    except (PdfReadError, ValueError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        raise InvalidPdf("El PDF está dañado o su estructura no se puede leer.") from exc
    if not any(page.has_text for page in pages):
        raise InvalidPdf("El PDF no tiene texto seleccionable. Usa una copia con texto.")
    return pages


def page_blocks(text: str, revision: str, number: int) -> Page:
    blocks = []
    cursor = 0
    for part in re.split(r"(\n[ \t]*\n+)", text):
        content = part.strip()
        if content:
            start = cursor + len(part) - len(part.lstrip())
            blocks.append(
                Block(
                    f"{revision}-{number}-{len(blocks) + 1}",
                    number,
                    start,
                    start + len(content),
                    content,
                )
            )
        cursor += len(part)
    return Page(number, bool(blocks), blocks)


def to_markdown(pages: list[dict]) -> str:
    sections = []
    # Keep the physical page heading separate from document text with a fenced block.
    for page in pages:
        heading = f"## Página física {page['number']}"
        content = "\n\n".join(block["text"] for block in page["blocks"])
        if content:
            longest = max((len(match.group()) for match in re.finditer(r"`+", content)), default=0)
            fence = "`" * max(3, longest + 1)
            sections.append(f"{heading}\n\n{fence}\n{content}\n{fence}")
        else:
            sections.append(f"{heading}\n\nPágina sin texto seleccionable.")
    return "\n\n".join(sections) + "\n"
