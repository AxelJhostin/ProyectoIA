"""Compare the evidence retrievable from two existing extraction exports."""

import argparse
import hashlib
import json
import re
import sys
from dataclasses import asdict
from itertools import batched
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from consulta_documental.consultas.retrieval import BATCH_SIZE  # noqa: E402
from consulta_documental.consultas.vectors import encode, score  # noqa: E402
from consulta_documental.documentos.extraction import page_blocks  # noqa: E402
from consulta_documental.documentos.segmentation import segment  # noqa: E402
from consulta_documental.infraestructura import ollama  # noqa: E402

EXPORTS = {"pypdf": "txt", "docling": "md"}
TOP_K = 2


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def has_terms(text, terms):
    normalized = " ".join(text.casefold().split())
    return all(term.casefold() in normalized for term in terms)


def is_reference(case, document, page):
    return document == case["documento"] and page == case["pagina"]


def load_exports(run, documents, engine, compact):
    suffix = EXPORTS[engine]
    pages = {}
    fragments = {}
    for document, count in documents.items():
        pages[document] = {
            page: (run / engine / document / f"pagina-{page:04}.{suffix}").read_text(
                encoding="utf-8"
            )
            for page in range(1, count + 1)
        }
        fragments[document] = segment(
            [
                asdict(
                    page_blocks(
                        " ".join(text.split()) if compact else re.sub(r"[ \t]+", " ", text),
                        document,
                        page,
                    )
                )
                for page, text in pages[document].items()
            ]
        )
    return pages, fragments


def evaluate_case(case, pages, fragments, index, query):
    terms = case["terminos"]
    reference = case["documento"]
    result = {
        "id": case["id"],
        "grupo": case["grupo"],
        "pagina_contiene_terminos": has_terms(pages[reference][case["pagina"]], terms),
        "fragmentos_con_terminos": sum(
            has_terms(fragment.text, terms)
            for fragment in fragments[reference]
            if fragment.page_number == case["pagina"]
        ),
    }
    if query is None:
        return result
    start = perf_counter()
    ranked = sorted(
        (
            (score(query, vector), doc, fragment)
            for doc in case["seleccion"]
            for fragment, vector in zip(fragments[doc], index[doc], strict=True)
        ),
        key=lambda item: (-item[0], item[1], item[2].ordinal),
    )
    result["ranking_ms"] = round((perf_counter() - start) * 1000, 3)
    hits = [
        {
            "documento": doc,
            "pagina": fragment.page_number,
            "fragmento": fragment.ordinal,
            "inicio": fragment.start_offset,
            "fin": fragment.end_offset,
            "similitud": round(similarity, 6),
            "contiene_referencia": is_reference(case, doc, fragment.page_number)
            and has_terms(fragment.text, terms),
        }
        for similarity, doc, fragment in ranked
    ]
    result["rango_pagina"] = next(
        (
            rank
            for rank, hit in enumerate(hits, 1)
            if is_reference(case, hit["documento"], hit["pagina"])
        ),
        None,
    )
    result["rango_evidencia"] = next(
        (rank for rank, hit in enumerate(hits, 1) if hit["contiene_referencia"]), None
    )
    result["top_k"] = hits[:TOP_K]
    return result


def embed_fragments(fragments, profile, cache):
    missing = dict.fromkeys(
        fragment.text
        for document in fragments.values()
        for fragment in document
        if fragment.text not in cache
    )
    for batch in batched(missing, BATCH_SIZE):
        vectors = ollama.embed(list(batch), profile)
        cache.update((text, encode(vector)) for text, vector in zip(batch, vectors, strict=True))
    return {doc: [cache[f.text] for f in chunks] for doc, chunks in fragments.items()}


def summarize(rows, use_ollama):
    result = {
        "casos": len(rows),
        "paginas_con_terminos": sum(row["pagina_contiene_terminos"] for row in rows),
        "casos_con_fragmento": sum(bool(row["fragmentos_con_terminos"]) for row in rows),
    }
    if use_ollama:
        for key in ("pagina", "evidencia"):
            ranks = [row[f"rango_{key}"] for row in rows]
            result[f"{key}_top_1"] = ranks.count(1)
            result[f"{key}_top_2"] = sum(rank in (1, 2) for rank in ranks)
            result[f"{key}_mrr"] = round(sum(1 / rank for rank in ranks if rank) / len(ranks), 4)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extraccion", type=Path, required=True)
    parser.add_argument("--casos", type=Path, required=True)
    parser.add_argument("--salida", type=Path, required=True)
    parser.add_argument("--ollama", action="store_true", help="Ejecuta la recuperación vectorial.")
    args = parser.parse_args()

    manifest = read_json(args.extraccion / "manifest.json")
    annotation = read_json(args.casos)
    hashes = {entry["id"]: entry["sha256"] for entry in manifest["archivos"]}
    documents = {entry["id"]: entry["paginas_fisicas"] for entry in manifest["archivos"]}
    cases = annotation["casos"]
    if annotation["sha256"] != hashes:
        raise ValueError("Los casos anotados pertenecen a otro conjunto de PDF.")
    if not cases or len({case["id"] for case in cases}) != len(cases):
        raise ValueError("Anota al menos un caso y usa identificadores únicos.")
    for case in cases:
        reference = case["documento"]
        selected = case["seleccion"]
        if (
            reference not in selected
            or not set(selected) <= documents.keys()
            or len(set(selected)) != len(selected)
            or not 1 <= case["pagina"] <= documents[reference]
            or not case["terminos"]
            or not all(term.strip() for term in case["terminos"])
            or not case["pregunta"].strip()
        ):
            raise ValueError(f"Referencia o selección inválida en {case['id']}.")

    profile = ollama.embedding_profile() if args.ollama else None
    queries = [None] * len(cases)
    if profile:
        queries = ollama.embed([ollama.QUERY_PREFIX + case["pregunta"] for case in cases], profile)

    variants = []
    cache = {}
    for engine in EXPORTS:
        for compact in (False, True):
            pages, fragments = load_exports(args.extraccion, documents, engine, compact)
            index = embed_fragments(fragments, profile, cache) if profile else {}
            rows = [
                evaluate_case(case, pages, fragments, index, query)
                for case, query in zip(cases, queries, strict=True)
            ]
            groups = sorted({row["grupo"] for row in rows})
            variant = {
                "motor": engine,
                "segmentacion": "pagina_compactada" if compact else "bloques_de_exportacion",
                "fragmentos": sum(map(len, fragments.values())),
                "total": summarize(rows, bool(profile)),
                "grupos": {
                    group: summarize([r for r in rows if r["grupo"] == group], bool(profile))
                    for group in groups
                },
                "casos": rows,
            }
            variants.append(variant)
            print(
                f"{engine} | {variant['segmentacion']} | {variant['total']}",
                flush=True,
            )
    if profile and ollama.embedding_profile() != profile:
        raise ValueError("El modelo de embeddings cambió durante el ensayo.")
    report = {
        "modo": "vectorial" if profile else "cobertura",
        "modelo": asdict(profile) if profile else None,
        "top_k": TOP_K,
        "sha256_casos": hashlib.sha256(args.casos.read_bytes()).hexdigest(),
        "sha256_pdf": hashes,
        "variantes": variants,
    }
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    with args.salida.open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
