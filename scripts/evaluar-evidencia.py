"""Compare the evidence retrievable from two existing extraction exports."""

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from collections import defaultdict
from contextlib import ExitStack, closing
from dataclasses import asdict
from itertools import batched
from pathlib import Path
from statistics import median
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from consulta_documental.consultas.retrieval import BATCH_SIZE  # noqa: E402
from consulta_documental.consultas.vectors import encode, score  # noqa: E402
from consulta_documental.documentos.extraction import page_blocks  # noqa: E402
from consulta_documental.documentos.segmentation import segment  # noqa: E402
from consulta_documental.infraestructura import ollama  # noqa: E402

EXPORTS = {"pypdf": "txt", "docling": "md"}
TOP_K = 2
RRF_DEPTH = 20
RRF_CONSTANT = 60
METHODS = ("vectorial", "bm25", "rrf")
STOP_WORDS = frozenset(
    "a al con cuál cuáles cuánto cuánta cuántos cuántas de del el en es fue la las "
    "le lo los o para por qué que se sin su sus un una y".split()
)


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


def coverage(case, pages, fragments):
    terms = case["terminos"]
    reference = case["documento"]
    return {
        "id": case["id"],
        "grupo": case["grupo"],
        "pagina_contiene_terminos": has_terms(pages[reference][case["pagina"]], terms),
        "fragmentos_con_terminos": sum(
            has_terms(fragment.text, terms)
            for fragment in fragments[reference]
            if fragment.page_number == case["pagina"]
        ),
    }


def vector_ranking(selected, fragments, index, query):
    return sorted(
        (
            (score(query, vector), doc, fragment)
            for doc in selected
            for fragment, vector in zip(fragments[doc], index[doc], strict=True)
        ),
        key=lambda item: (-item[0], item[1], item[2].ordinal),
    )


def evaluate_ranking(case, ranked, ms, score_key):
    hits = [
        {
            "documento": doc,
            "pagina": fragment.page_number,
            "fragmento": fragment.ordinal,
            "inicio": fragment.start_offset,
            "fin": fragment.end_offset,
            score_key: round(value, 6),
            "contiene_referencia": is_reference(case, doc, fragment.page_number)
            and has_terms(fragment.text, case["terminos"]),
        }
        for value, doc, fragment in ranked
    ]
    return {
        "ranking_ms": round(ms, 3),
        "rango_pagina": next(
            (
                rank
                for rank, hit in enumerate(hits, 1)
                if is_reference(case, hit["documento"], hit["pagina"])
            ),
            None,
        ),
        "rango_evidencia": next(
            (rank for rank, hit in enumerate(hits, 1) if hit["contiene_referencia"]), None
        ),
        "top_k": hits[:TOP_K],
    }


def evaluate_case(case, pages, fragments, index, query):
    result = coverage(case, pages, fragments)
    if query is not None:
        start = perf_counter()
        ranking = vector_ranking(case["seleccion"], fragments, index, query)
        result.update(evaluate_ranking(case, ranking, (perf_counter() - start) * 1000, "similitud"))
    return result


def prepare_fts(database, selected, fragments):
    # Corpus statistics and candidates both use only the selected documents.
    database.execute("CREATE VIRTUAL TABLE lexical USING fts5(text, tokenize='unicode61')")
    entries = [(doc, part) for doc in selected for part in fragments[doc]]
    database.executemany(
        "INSERT INTO lexical(rowid, text) VALUES (?, ?)",
        ((rowid, part.text) for rowid, (_, part) in enumerate(entries, 1)),
    )
    return entries


def lexical_ranking(database, entries, question):
    words = dict.fromkeys(re.findall(r"[^\W_]+", question.lower()))
    expression = " OR ".join(f'"{term}"' for term in words if term not in STOP_WORDS)
    if not expression:
        return []
    matches = database.execute(
        "SELECT rowid, bm25(lexical) FROM lexical WHERE lexical MATCH ? ORDER BY 2, rowid",
        (expression,),
    )
    return [(bm25, *entries[rowid - 1]) for rowid, bm25 in matches]


def fuse_rankings(*rankings):
    weights = defaultdict(float)
    for ranking in rankings:
        for rank, (_, doc, fragment) in enumerate(ranking[:RRF_DEPTH], 1):
            weights[doc, fragment] += 1 / (RRF_CONSTANT + rank)
    return sorted(
        ((value, doc, fragment) for (doc, fragment), value in weights.items()),
        key=lambda item: (-item[0], item[1], item[2].ordinal),
    )


def hybrid_rows(cases, queries, pages, fragments, index):
    rows = {method: [] for method in METHODS}
    scopes = {}
    with ExitStack() as resources:
        for case, (query, embedding_ms) in zip(cases, queries, strict=True):
            selected = tuple(sorted(case["seleccion"]))
            if selected not in scopes:
                database = resources.enter_context(closing(sqlite3.connect(":memory:")))
                scopes[selected] = database, prepare_fts(database, selected, fragments)
            database, entries = scopes[selected]
            base = coverage(case, pages, fragments)

            start = perf_counter()
            vector = vector_ranking(selected, fragments, index, query)
            vector_ms = (perf_counter() - start) * 1000
            start = perf_counter()
            lexical = lexical_ranking(database, entries, case["pregunta"])
            lexical_ms = (perf_counter() - start) * 1000
            start = perf_counter()
            fused = fuse_rankings(vector, lexical)
            hybrid_ms = vector_ms + lexical_ms + (perf_counter() - start) * 1000

            for method, ranking, elapsed, embed_ms in (
                ("vectorial", vector, vector_ms, embedding_ms),
                ("bm25", lexical, lexical_ms, 0.0),
                ("rrf", fused, hybrid_ms, embedding_ms),
            ):
                rows[method].append(
                    {
                        **base,
                        **evaluate_ranking(case, ranking, elapsed, "puntuacion"),
                        "embedding_ms": round(embed_ms, 3),
                        "consulta_ms": round(elapsed + embed_ms, 3),
                    }
                )
    return rows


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
    if "consulta_ms" in rows[0]:
        result["mediana_ranking_ms"] = round(median(row["ranking_ms"] for row in rows), 3)
        result["mediana_consulta_ms"] = round(median(row["consulta_ms"] for row in rows), 3)
    return result


def report_variant(engine, compact, fragments, rows, use_ollama):
    return {
        "motor": engine,
        "segmentacion": "pagina_compactada" if compact else "bloques_de_exportacion",
        "fragmentos": sum(map(len, fragments.values())),
        "total": summarize(rows, use_ollama),
        "grupos": {
            group: summarize([row for row in rows if row["grupo"] == group], use_ollama)
            for group in sorted({row["grupo"] for row in rows})
        },
        "casos": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extraccion", type=Path, required=True)
    parser.add_argument("--casos", type=Path, required=True)
    parser.add_argument("--salida", type=Path, required=True)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--ollama", action="store_true", help="Ejecuta la recuperación vectorial.")
    modes.add_argument(
        "--hibrida", action="store_true", help="Compara vectores de Ollama, BM25 y RRF con pypdf."
    )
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

    profile = ollama.embedding_profile() if args.ollama or args.hibrida else None
    queries = [None] * len(cases)
    if args.hibrida:
        # Discard the warm-up so cold loading does not enter the comparison.
        ollama.embed(["Calentamiento del ensayo"], profile)
        queries = []
        for case in cases:
            start = perf_counter()
            (query,) = ollama.embed([ollama.QUERY_PREFIX + case["pregunta"]], profile)
            queries.append((query, (perf_counter() - start) * 1000))
    elif profile:
        queries = ollama.embed([ollama.QUERY_PREFIX + case["pregunta"] for case in cases], profile)

    variants = []
    cache = {}
    for engine in ("pypdf",) if args.hibrida else EXPORTS:
        for compact in (False, True):
            pages, fragments = load_exports(args.extraccion, documents, engine, compact)
            index = embed_fragments(fragments, profile, cache) if profile else {}
            if args.hibrida:
                for method, rows in hybrid_rows(cases, queries, pages, fragments, index).items():
                    variant = report_variant(engine, compact, fragments, rows, True)
                    variants.append({"metodo": method, **variant})
                    print(f"{variant['segmentacion']} | {method} | {variant['total']}", flush=True)
            else:
                rows = [
                    evaluate_case(case, pages, fragments, index, query)
                    for case, query in zip(cases, queries, strict=True)
                ]
                variant = report_variant(engine, compact, fragments, rows, bool(profile))
                variants.append(variant)
                print(f"{engine} | {variant['segmentacion']} | {variant['total']}", flush=True)
    if profile and ollama.embedding_profile() != profile:
        raise ValueError("El modelo de embeddings cambió durante el ensayo.")
    report = {
        "modo": "hibrida" if args.hibrida else ("vectorial" if profile else "cobertura"),
        "modelo": asdict(profile) if profile else None,
        "top_k": TOP_K,
        "sha256_casos": hashlib.sha256(args.casos.read_bytes()).hexdigest(),
        "sha256_pdf": hashes,
        "variantes": variants,
    }
    if args.hibrida:
        report.update(
            sqlite=sqlite3.sqlite_version,
            rrf={"profundidad_por_ranking": RRF_DEPTH, "constante": RRF_CONSTANT},
        )
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    with args.salida.open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
