"""Build a revision index and search only the user's current selection."""

import json
import logging
import sqlite3
from itertools import batched

from consulta_documental.consultas.metrics import QueryMetrics
from consulta_documental.consultas.vectors import encode
from consulta_documental.documentos.segmentation import segment, segment_compact_pages
from consulta_documental.infraestructura import ollama
from consulta_documental.infraestructura.library import IndexConflict, Library

BATCH_SIZE = 8
LOGGER = logging.getLogger(__name__)


def index_document(library: Library, document: sqlite3.Row) -> None:
    identifier, revision = document["id"], document["revision"]
    try:
        if not library.begin_index(identifier, revision):
            return
        segment_pages = segment_compact_pages if library.compact_pages else segment
        fragments = segment_pages(json.loads(document["pages"]))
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
        return library.top_fragments(scope, profile, query, top_k)
