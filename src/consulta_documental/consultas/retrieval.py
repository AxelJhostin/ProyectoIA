"""Build a revision index and search only the user's current selection."""

import json
import logging
import sqlite3
from itertools import batched

from consulta_documental.consultas.conditions import supports_requested_cause
from consulta_documental.consultas.metrics import QueryMetrics
from consulta_documental.consultas.questions import question_parts
from consulta_documental.consultas.vectors import encode
from consulta_documental.documentos.segmentation import index_fragments
from consulta_documental.documentos.tables import requests_measurement, table_operation
from consulta_documental.infraestructura import ollama
from consulta_documental.infraestructura.library import IndexConflict, Library

BATCH_SIZE = 8
PART_CANDIDATES = 4
LOGGER = logging.getLogger(__name__)


def index_document(library: Library, document: sqlite3.Row) -> None:
    identifier, revision = document["id"], document["revision"]
    try:
        if not library.begin_index(identifier, revision):
            return
        fragments = index_fragments(json.loads(document["pages"]), library.compact_pages)
        if not fragments:
            raise ValueError("El documento extraído no contiene fragmentos indexables.")
        profile = ollama.embedding_profile()
        indexed = []
        for batch in batched(fragments, BATCH_SIZE):
            vectors = ollama.embed([fragment.text for fragment in batch], profile)
            indexed.extend(
                (fragment, encode(vector)) for fragment, vector in zip(batch, vectors, strict=True)
            )
        if ollama.embedding_profile() != profile:
            raise IndexConflict("El modelo de embeddings cambió durante la indexación. Reintenta.")
        library.publish_index(identifier, revision, profile, indexed)
    except (ValueError, ollama.EmbeddingUnavailable) as exc:
        library.fail_index(identifier, revision, str(exc))
    except Exception:
        LOGGER.error("Fallo de indexación para el documento %s", identifier)
        library.fail_index(
            identifier, revision, "No se pudo guardar el índice. Comprueba el almacenamiento local."
        )


def search(
    library: Library,
    ids: tuple[str, ...],
    question: str,
    top_k: int,
    metrics: QueryMetrics | None = None,
    *,
    prefer_rows: bool = False,
) -> list[dict]:
    metrics = metrics or QueryMetrics()
    with metrics.phase("preparar_indice"):
        library.search_scope(ids)
        profile = ollama.embedding_profile()
        scope = library.search_scope(ids, profile)
    with metrics.phase("embedding"):
        (query,) = ollama.embed([ollama.QUERY_PREFIX + question], profile, usage=metrics.usage)
    with metrics.phase("recuperacion"):
        if ollama.embedding_profile() != profile:
            raise IndexConflict(
                "El modelo de embeddings cambió durante la búsqueda. Inténtalo de nuevo."
            )
        hits = library.top_fragments(scope, profile, query, top_k, question if prefer_rows else "")
    if (
        not prefer_rows
        or top_k < 2
        or table_operation(question)
        or any(hit.get("tabla") and requests_measurement(question, hit["tabla"]) for hit in hits)
    ):
        return hits
    parts = question_parts(question)
    if not parts:
        return hits
    usage: dict[str, int] = {}
    with metrics.phase("embedding_partes"):
        vectors = ollama.embed([ollama.QUERY_PREFIX + part for part in parts], profile, usage=usage)
    metrics.usage.update({f"partes_{key}": value for key, value in usage.items()})
    with metrics.phase("recuperacion_partes"):
        if ollama.embedding_profile() != profile:
            raise IndexConflict(
                "El modelo de embeddings cambió durante la búsqueda. Inténtalo de nuevo."
            )
        best = [
            library.top_fragments(scope, profile, vector, PART_CANDIDATES) for vector in vectors
        ]
        if not all(best):
            return hits
        candidates = [
            next(
                (hit for hit in result if supports_requested_cause(part, [hit["texto_contexto"]])),
                result[0],
            )
            for part, result in zip(parts, best, strict=True)
        ]
        identities = {(hit["documento_id"], hit["fragmento"]) for hit in candidates}
        original = {(hit["documento_id"], hit["fragmento"]) for hit in hits}
        if len(identities) != len(parts) or identities == original:
            return hits
        return [hit | {"recuperado_por_partes": True} for hit in candidates]
