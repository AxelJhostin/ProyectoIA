"""Audit compacted search fragments against the original PDF extraction."""

import argparse
import hashlib
import json
import re
import sys
from dataclasses import asdict
from pathlib import Path

from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from consulta_documental.consultas.answers import build_context, validate_answer  # noqa: E402
from consulta_documental.documentos.extraction import page_blocks  # noqa: E402
from consulta_documental.documentos.segmentation import segment  # noqa: E402


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def compact(text):
    return " ".join(text.split())


def compact_with_ranges(text):
    ranges = []
    previous_end = None
    for word in re.finditer(r"\S+", text):
        if previous_end is not None:
            ranges.append((previous_end, word.start()))
        ranges.extend((index, index + 1) for index in range(word.start(), word.end()))
        previous_end = word.end()
    return compact(text), ranges


def locate(ranges, start, end):
    if not 0 <= start < end <= len(ranges):
        raise ValueError("Rango compactado fuera de la página física.")
    return ranges[start][0], ranges[end - 1][1]


def load_pages(run, manifest):
    pages = {}
    fragments = {}
    for entry in manifest["archivos"]:
        document = entry["id"]
        path = Path(entry["ruta"])
        pages[document] = {}
        with path.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != entry["sha256"]:
                raise ValueError(f"El PDF {document} cambió desde la extracción.")
            source.seek(0)
            reader = PdfReader(source, strict=True)
            if len(reader.pages) != entry["paginas_fisicas"]:
                raise ValueError(f"El PDF {document} tiene otra cantidad de páginas.")
            for number, page in enumerate(reader.pages, 1):
                original = page.extract_text() or ""
                normalized, ranges = compact_with_ranges(original)
                export = run / "pypdf" / document / f"pagina-{number:04}.txt"
                if normalized != compact(export.read_text(encoding="utf-8")):
                    raise ValueError(f"El texto de {document}, página {number}, cambió.")
                pages[document][number] = original, normalized, ranges
        fragments[document] = segment(
            [
                asdict(page_blocks(normalized, document, number))
                for number, (_, normalized, _) in pages[document].items()
            ]
        )
    return pages, fragments


def audit_fragments(pages, fragments):
    naive_offsets = 0
    for doc, parts in fragments.items():
        for part in parts:
            original, _, ranges = pages[doc][part.page_number]
            start, end = locate(ranges, part.start_offset, part.end_offset)
            if compact(original[start:end]) != part.text:
                raise ValueError(f"El fragmento {doc}:{part.ordinal} no vuelve al original.")
            naive_offsets += original[part.start_offset : part.end_offset] != part.text
    return naive_offsets


def hit_for(doc, fragment, revision, start, text):
    return {
        "documento_id": doc,
        "revision_id": revision,
        "nombre": doc,
        "fragmento": fragment.ordinal,
        "bloque_id": fragment.block_id,
        "pagina": fragment.page_number,
        "inicio": start,
        "texto": text,
    }


def quote_span(text, terms):
    if terms:
        matches = [re.search(re.escape(term), text, re.IGNORECASE) for term in terms]
        if not all(matches):
            raise ValueError("El fragmento anotado ya no contiene los términos de referencia.")
        return min(match.start() for match in matches), max(match.end() for match in matches)
    words = list(re.finditer(r"\S+", text))
    return words[len(words) // 2].start(), words[min(len(words) // 2 + 2, len(words) - 1)].end()


def validate_probe(source_id, quote, sent, doc, page):
    raw = json.dumps(
        {
            "estado": "respuesta",
            "respuesta": "Cotejo del rango.",
            "citas": [{"id": source_id, "texto": quote}],
        },
        ensure_ascii=False,
    )
    (citation,) = validate_answer(raw, sent).citas
    if (citation.documento_id, citation.pagina) != (doc, page):
        raise ValueError("El validador cambió el documento o la página de la cita.")
    return citation


def source_ids(sent):
    return {(item["documento_id"], item["fragmento"]): key for key, item in sent.items()}


def audit_original_blocks(original, doc, number, start, end, quote):
    blocks = [
        block
        for block in page_blocks(original, doc, number).blocks
        if block.start_offset < end and block.end_offset > start
    ]
    slices = (
        original[max(start, block.start_offset) : min(end, block.end_offset)] for block in blocks
    )
    if compact(" ".join(slices)) != quote:
        raise ValueError("Los bloques de origen no reconstruyen la cita.")
    return len(blocks)


def audit_ranking(cases, ranked, pages, fragments, hashes):
    audit = []
    for row in ranked:
        case = cases[row["id"]]
        compact_hits, raw_hits, probes = [], [], []
        for hit in row["top_k"]:
            doc, number = hit["documento"], hit["pagina"]
            part = fragments[doc][hit["fragmento"] - 1]
            if doc not in case["seleccion"] or (number, hit["inicio"], hit["fin"]) != (
                part.page_number,
                part.start_offset,
                part.end_offset,
            ):
                raise ValueError("El resultado guardado no coincide con el fragmento reconstruido.")
            original, normalized, ranges = pages[doc][number]
            start, end = locate(ranges, part.start_offset, part.end_offset)
            raw_hits.append(hit_for(doc, part, hashes[doc], start, original[start:end]))
            compact_hits.append(hit_for(doc, part, hashes[doc], part.start_offset, part.text))
            first, last = quote_span(
                part.text, case["terminos"] if hit["contiene_referencia"] else []
            )
            probes.append((doc, part, original, normalized, ranges, part.text[first:last], hit))

        _, compact_sent = build_context(case["pregunta"], compact_hits)
        _, raw_sent = build_context(case["pregunta"], raw_hits)
        compact_ids = source_ids(compact_sent)
        raw_ids = source_ids(raw_sent)
        for doc, part, original, normalized, ranges, quote, hit in probes:
            compact_id = compact_ids.get((doc, part.ordinal))
            raw_id = raw_ids.get((doc, part.ordinal))
            result = {
                "caso": row["id"],
                "documento": doc,
                "pagina": part.page_number,
                "fragmento": part.ordinal,
                "referencia": hit["contiene_referencia"],
                "en_contexto_compactado": compact_id is not None,
                "en_contexto_literal": raw_id is not None,
            }
            if compact_id is not None:
                citation = validate_probe(compact_id, quote, compact_sent, doc, part.page_number)
                start, end = locate(ranges, citation.inicio, citation.fin)
                if (
                    normalized[citation.inicio : citation.fin] != quote
                    or compact(original[start:end]) != quote
                ):
                    raise ValueError("La cita compactada no resuelve el rango de origen.")
                result["rango_compactado"] = [citation.inicio, citation.fin]
                result["rango_original"] = [start, end]
                result["bloques_originales"] = audit_original_blocks(
                    original, doc, part.page_number, start, end, quote
                )
            if raw_id is not None:
                offset = part.text.index(quote)
                start, end = locate(
                    ranges, part.start_offset + offset, part.start_offset + offset + len(quote)
                )
                citation = validate_probe(
                    raw_id, original[start:end], raw_sent, doc, part.page_number
                )
                if (citation.inicio, citation.fin) != (start, end):
                    raise ValueError("La cita literal no coincide con el rango de origen.")
                result["rango_literal_directo"] = [citation.inicio, citation.fin]
            audit.append(result)
    return audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extraccion", type=Path, required=True)
    parser.add_argument("--ranking", type=Path, required=True)
    parser.add_argument("--casos", type=Path, required=True)
    parser.add_argument("--salida", type=Path, required=True)
    args = parser.parse_args()

    manifest = read_json(args.extraccion / "manifest.json")
    ranking = read_json(args.ranking)
    annotation = read_json(args.casos)
    hashes = {entry["id"]: entry["sha256"] for entry in manifest["archivos"]}
    if (
        hashes != annotation["sha256"]
        or hashes != ranking["sha256_pdf"]
        or hashlib.sha256(args.casos.read_bytes()).hexdigest() != ranking["sha256_casos"]
    ):
        raise ValueError("El ranking, los casos y el manifiesto pertenecen a corridas distintas.")
    (variant,) = [
        entry
        for entry in ranking["variantes"]
        if entry["motor"] == "pypdf"
        and entry.get("metodo") == "vectorial"
        and entry["segmentacion"] == "pagina_compactada"
    ]
    pages, fragments = load_pages(args.extraccion, manifest)
    naive_offsets = audit_fragments(pages, fragments)
    rows = audit_ranking(
        {case["id"]: case for case in annotation["casos"]},
        variant["casos"],
        pages,
        fragments,
        hashes,
    )
    report = {
        "pdf": len(pages),
        "paginas": sum(map(len, pages.values())),
        "fragmentos": sum(map(len, fragments.values())),
        "rangos_compactados_distintos_del_texto_original": naive_offsets,
        "candidatos_top_2": len(rows),
        "citas_compactadas_proyectadas": sum("rango_original" in row for row in rows),
        "citas_literales_directas": sum("rango_literal_directo" in row for row in rows),
        "citas_que_cruzan_bloques": sum(row.get("bloques_originales", 0) > 1 for row in rows),
        "referencias_compactadas": sum(
            row["referencia"] and row["en_contexto_compactado"] for row in rows
        ),
        "referencias_literales": sum(
            row["referencia"] and row["en_contexto_literal"] for row in rows
        ),
    }
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    with args.salida.open("x", encoding="utf-8") as output:
        json.dump({**report, "casos": rows}, output, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
