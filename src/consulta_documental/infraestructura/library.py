"""SQLite persistence and storage of immutable PDF originals."""

import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from heapq import nsmallest
from pathlib import Path
from typing import BinaryIO
from uuid import UUID, uuid4

from consulta_documental.consultas.vectors import (
    BLOCK_PROSE_PIPELINE,
    COMPACT_PROSE_PIPELINE,
    DIMENSIONS,
    PIPELINE,
    SUPPORTED_PIPELINES,
    EmbeddingProfile,
    score,
)
from consulta_documental.documentos.extraction import InvalidPdf, Page
from consulta_documental.documentos.provenance import PageProjection, SourceRange
from consulta_documental.documentos.segmentation import PROJECTED_PREFIX, Fragment, table_text
from consulta_documental.documentos.tables import (
    requested_columns,
    requests_measurement,
    table_operation,
)


def names_row(row: sqlite3.Row, question: str) -> bool:
    if not row["block_id"].startswith("table:"):
        return False
    entity, fields = row["text"].split("\n", 1)
    headers = [field.partition(": ")[0] for field in fields.split("; ") if ": " in field]
    table = {"values": [entity], "headers": ["", *headers]}
    return requests_measurement(question, table) or (
        table_operation(question) in {"máximo", "mínimo"}
        and bool(requested_columns(question, table))
    )


class UploadTooLarge(InvalidPdf):
    pass


class IndexConflict(ValueError):
    pass


UNAVAILABLE_STATES = ("retirando", "error_borrado")


class Library:
    def __init__(self, root: Path, *, compact_pages: bool = False) -> None:
        self.originals = root / "originals"
        self.database = root / "biblioteca.sqlite3"
        self.compact_pages = compact_pages

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def start(self) -> None:
        self.originals.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, sha256 TEXT NOT NULL,
                    job_id TEXT NOT NULL UNIQUE, revision TEXT NOT NULL,
                    state TEXT NOT NULL, error TEXT, pages TEXT
                )"""
            )
            db.execute(
                """UPDATE documents SET state = 'error', error = ?
                WHERE state IN ('en_cola', 'procesando')""",
                ("La extracción se interrumpió. Puedes reintentar con el original conservado.",),
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS vector_indexes (
                    document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
                    revision TEXT NOT NULL, model TEXT NOT NULL, digest TEXT NOT NULL,
                    dimensions INTEGER NOT NULL, pipeline TEXT NOT NULL
                )"""
            )
            db.execute(
                f"""CREATE TABLE IF NOT EXISTS fragments (
                    document_id TEXT NOT NULL REFERENCES vector_indexes(document_id) ON DELETE CASCADE,
                    ordinal INTEGER NOT NULL, block_id TEXT NOT NULL, page_number INTEGER NOT NULL,
                    start_offset INTEGER NOT NULL, end_offset INTEGER NOT NULL, text TEXT NOT NULL,
                    vector BLOB NOT NULL CHECK(length(vector) = {4 * DIMENSIONS}),
                    PRIMARY KEY (document_id, ordinal)
                )"""
            )
            db.execute(
                """UPDATE documents SET state = 'extraido', error = ?
                WHERE state IN ('indice_en_cola', 'indexando')""",
                ("La indexación se interrumpió. Puedes volver a indexar.",),
            )
            db.execute("CREATE TABLE IF NOT EXISTS completed_deletions (job_id TEXT PRIMARY KEY)")
            known = {row["id"] for row in db.execute("SELECT id FROM documents")}
        for path in self.originals.iterdir():
            try:
                internal = UUID(hex=path.stem).hex == path.stem
            except ValueError:
                continue
            if internal and (
                path.suffix == ".part" or (path.suffix == ".pdf" and path.stem not in known)
            ):
                path.unlink(missing_ok=True)

    def ping(self) -> None:
        with closing(self.connect()) as db:
            db.execute("SELECT id FROM documents LIMIT 1")

    def original(self, identifier: str) -> Path:
        return self.originals / f"{identifier}.pdf"

    def save_upload(self, name: str, source: BinaryIO, max_bytes: int) -> tuple[str, str, str]:
        name = name.replace("\\", "/").rsplit("/", 1)[-1]
        if Path(name).suffix.lower() != ".pdf" or len(name) > 255:
            raise InvalidPdf("Selecciona un archivo con extensión .pdf y nombre válido.")
        if source.read(5) != b"%PDF-":
            raise InvalidPdf("El archivo no tiene una cabecera PDF válida.")
        source.seek(0)
        identifier, job, revision = (uuid4().hex for _ in range(3))
        temporary = self.originals / f"{identifier}.part"
        final = self.original(identifier)
        digest = hashlib.sha256()
        size = 0
        try:
            with temporary.open("xb") as dest:
                while chunk := source.read(64 * 1024):
                    size += len(chunk)
                    if size > max_bytes:
                        raise UploadTooLarge("El PDF supera el tamaño permitido.")
                    digest.update(chunk)
                    dest.write(chunk)
            with closing(self.connect()) as db, db:
                db.execute(
                    """INSERT INTO documents (id, name, sha256, job_id, revision, state)
                    VALUES (?, ?, ?, ?, ?, 'en_cola')""",
                    (identifier, name, digest.hexdigest(), job, revision),
                )
                temporary.replace(final)
        except Exception:
            temporary.unlink(missing_ok=True)
            final.unlink(missing_ok=True)
            raise
        return identifier, job, revision

    def list_documents(self) -> list[dict]:
        with closing(self.connect()) as db:
            return [
                self.metadata(row)
                for row in db.execute("SELECT * FROM documents ORDER BY rowid DESC")
            ]

    def document(self, identifier: str) -> sqlite3.Row | None:
        with closing(self.connect()) as db:
            return db.execute("SELECT * FROM documents WHERE id = ?", (identifier,)).fetchone()

    def job(self, identifier: str) -> dict | None:
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM documents WHERE job_id = ?", (identifier,)).fetchone()
            if row:
                return self.metadata(row)
            deleted = db.execute(
                "SELECT 1 FROM completed_deletions WHERE job_id = ?", (identifier,)
            ).fetchone()
        return {"estado": "eliminado", "trabajo_id": identifier} if deleted else None

    @staticmethod
    def metadata(row: sqlite3.Row) -> dict:
        pages = json.loads(row["pages"]) if row["pages"] else []
        return {
            "id": row["id"],
            "nombre": row["name"],
            "estado": row["state"],
            "trabajo_id": row["job_id"],
            "paginas": len(pages),
            "paginas_sin_texto": [p["number"] for p in pages if not p["has_text"]],
            "error": row["error"],
        }

    def begin_extraction(self, identifier: str, revision: str) -> bool:
        with closing(self.connect()) as db, db:
            return (
                db.execute(
                    """UPDATE documents SET state = 'procesando'
                WHERE id = ? AND revision = ? AND state = 'en_cola'""",
                    (identifier, revision),
                ).rowcount
                == 1
            )

    def complete(self, identifier: str, revision: str, pages: list[Page]) -> None:
        with closing(self.connect()) as db, db:
            db.execute(
                """UPDATE documents SET state = 'extraido', pages = ?
                WHERE id = ? AND revision = ? AND state = 'procesando'""",
                (
                    json.dumps([asdict(page) for page in pages], ensure_ascii=False),
                    identifier,
                    revision,
                ),
            )

    def fail(self, identifier: str, revision: str, reason: str) -> None:
        with closing(self.connect()) as db, db:
            db.execute(
                """UPDATE documents SET state = 'error', error = ?
                WHERE id = ? AND revision = ? AND state = 'procesando'""",
                (reason, identifier, revision),
            )

    def retry(self, identifier: str) -> sqlite3.Row | None:
        with closing(self.connect()) as db, db:
            return db.execute(
                """UPDATE documents SET error = NULL, state = CASE state
                    WHEN 'error' THEN 'en_cola'
                    WHEN 'extraido' THEN 'indice_en_cola'
                    WHEN 'error_borrado' THEN 'retirando'
                END
                WHERE id = ? AND error IS NOT NULL AND state IN ('error', 'extraido', 'error_borrado')
                RETURNING id, job_id, revision, state, pages""",
                (identifier,),
            ).fetchone()

    def queue_deletion(self, identifier: str) -> tuple[str, bool] | None:
        with closing(self.connect()) as db, db:
            queued = db.execute(
                """UPDATE documents SET state = 'retirando', error = NULL
                WHERE id = ? AND state != 'retirando' RETURNING job_id""",
                (identifier,),
            ).fetchone()
            if queued:
                return queued["job_id"], True
            pending = db.execute(
                "SELECT job_id FROM documents WHERE id = ? AND state = 'retirando'", (identifier,)
            ).fetchone()
        return (pending["job_id"], False) if pending else None

    def pending_deletions(self) -> list[str]:
        with closing(self.connect()) as db:
            return [
                row["id"]
                for row in db.execute("SELECT id FROM documents WHERE state = 'retirando'")
            ]

    def remove_original_and_index(self, identifier: str) -> None:
        row = self.document(identifier)
        if not row or row["state"] != "retirando":
            return
        self.original(row["id"]).unlink(missing_ok=True)
        with closing(self.connect()) as db, db:
            if db.execute(
                "DELETE FROM documents WHERE id = ? AND state = 'retirando'", (identifier,)
            ).rowcount:
                db.execute("INSERT INTO completed_deletions VALUES (?)", (row["job_id"],))

    def fail_deletion(self, identifier: str) -> None:
        with closing(self.connect()) as db, db:
            db.execute(
                """UPDATE documents SET state = 'error_borrado', error = ?
                WHERE id = ? AND state = 'retirando'""",
                (
                    "No se completó el borrado. Cierra el PDF si está abierto y reintenta.",
                    identifier,
                ),
            )

    def queue_index(self, identifier: str) -> sqlite3.Row | None:
        with closing(self.connect()) as db, db:
            return db.execute(
                """UPDATE documents SET state = 'indice_en_cola', error = NULL
                WHERE id = ? AND state IN ('extraido', 'listo')
                RETURNING id, job_id, revision, pages""",
                (identifier,),
            ).fetchone()

    def begin_index(self, identifier: str, revision: str) -> bool:
        with closing(self.connect()) as db, db:
            return (
                db.execute(
                    """UPDATE documents SET state = 'indexando'
                WHERE id = ? AND revision = ? AND state = 'indice_en_cola'""",
                    (identifier, revision),
                ).rowcount
                == 1
            )

    def fail_index(self, identifier: str, revision: str, reason: str) -> None:
        with closing(self.connect()) as db, db:
            db.execute(
                """UPDATE documents SET state = 'extraido', error = ?
                WHERE id = ? AND revision = ? AND state IN ('indice_en_cola', 'indexando')""",
                (reason, identifier, revision),
            )

    def publish_index(
        self,
        identifier: str,
        revision: str,
        profile: EmbeddingProfile,
        indexed: list[tuple[Fragment, bytes]],
    ) -> None:
        with closing(self.connect()) as db, db:
            updated = db.execute(
                """UPDATE documents SET state = 'listo', error = NULL
                WHERE id = ? AND revision = ? AND state = 'indexando'""",
                (identifier, revision),
            )
            if updated.rowcount != 1:
                raise IndexConflict("El documento cambió antes de publicar su índice.")
            db.execute("DELETE FROM vector_indexes WHERE document_id = ?", (identifier,))
            db.execute(
                "INSERT INTO vector_indexes VALUES (?, ?, ?, ?, ?, ?)",
                (
                    identifier,
                    revision,
                    profile.model,
                    profile.digest,
                    DIMENSIONS,
                    COMPACT_PROSE_PIPELINE if self.compact_pages else BLOCK_PROSE_PIPELINE,
                ),
            )
            db.executemany(
                """INSERT INTO fragments VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    (
                        identifier,
                        f.ordinal,
                        f.block_id,
                        f.page_number,
                        f.start_offset,
                        f.end_offset,
                        f.text,
                        vector,
                    )
                    for f, vector in indexed
                ),
            )

    def search_scope(
        self, ids: tuple[str, ...], profile: EmbeddingProfile | None = None
    ) -> dict[str, str]:
        marks = ",".join("?" for _ in ids)
        with closing(self.connect()) as db:
            indexes = db.execute(
                f"""SELECT i.* FROM vector_indexes i JOIN documents d
                ON d.id = i.document_id AND d.revision = i.revision AND d.state = 'listo'
                WHERE i.document_id IN ({marks})""",
                ids,
            ).fetchall()
        if len(indexes) != len(ids):
            raise IndexConflict("Cada documento seleccionado debe tener un índice listo.")
        if any(
            row["dimensions"] != DIMENSIONS
            or row["pipeline"] not in SUPPORTED_PIPELINES
            or (
                profile is not None
                and (row["model"], row["digest"]) != (profile.model, profile.digest)
            )
            for row in indexes
        ):
            raise IndexConflict(
                "El índice no coincide con el modelo vigente. Vuelve a indexar los PDF seleccionados."
            )
        return {row["document_id"]: row["revision"] for row in indexes}

    def top_fragments(
        self,
        scope: dict[str, str],
        profile: EmbeddingProfile,
        query: tuple[float, ...],
        top_k: int,
        question: str = "",
    ) -> list[dict]:
        matches = ",".join("(?, ?)" for _ in scope)
        pipelines = ",".join("?" for _ in SUPPORTED_PIPELINES)
        selection = [part for entry in scope.items() for part in entry]
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            rows = db.execute(
                f"""SELECT f.*, i.revision, i.pipeline, d.name AS document_name FROM fragments f
                JOIN vector_indexes i ON i.document_id = f.document_id
                JOIN documents d ON d.id = i.document_id AND d.revision = i.revision
                WHERE d.state = 'listo' AND (i.document_id, i.revision) IN (VALUES {matches})
                AND i.model = ? AND i.digest = ? AND i.dimensions = ? AND i.pipeline IN ({pipelines})""",
                (*selection, profile.model, profile.digest, DIMENSIONS, *SUPPORTED_PIPELINES),
            )
            aggregate = table_operation(question) in {"máximo", "mínimo"}
            ranked = nsmallest(
                max(top_k, 8) if aggregate else top_k,
                (
                    (
                        not names_row(row, question),
                        -score(query, row["vector"]),
                        row["document_id"],
                        row["ordinal"],
                        row,
                    )
                    for row in rows
                ),
            )
            if not (aggregate and ranked and not ranked[0][0]):
                ranked = ranked[:top_k]
            hits = self.resolve_hits(db, ranked)
        if self.search_scope(tuple(scope), profile) != scope:
            raise IndexConflict("La selección cambió durante la búsqueda. Inténtalo de nuevo.")
        return hits

    @staticmethod
    def resolve_hits(db: sqlite3.Connection, ranked: list[tuple]) -> list[dict]:
        pages = {}
        projections = {}
        hits = []
        for _, negative_score, identifier, _, row in ranked:
            number = row["page_number"]
            start, end, text = row["start_offset"], row["end_offset"], row["text"]
            projection = None
            table = None
            is_table = row["block_id"].startswith("table:")
            if (
                row["pipeline"] == PIPELINE
                or is_table
                or row["block_id"].startswith(PROJECTED_PREFIX)
            ):
                if identifier not in pages:
                    (encoded,) = db.execute(
                        "SELECT pages FROM documents WHERE id = ?", (identifier,)
                    ).fetchone()
                    pages[identifier] = {page["number"]: page for page in json.loads(encoded)}
                key = identifier, number
                if key not in projections:
                    projections[key] = PageProjection(pages[identifier][number]["blocks"])
                projection = projections[key]
                if is_table:
                    table = pages[identifier][number]["rows"][int(row["block_id"].split(":")[1])]
                    header = " ".join(table["headers"])
                    pos = table["header_start"]
                    if (
                        table_text(table) != text
                        or projection.text[pos : pos + len(header)] != header
                    ):
                        raise IndexConflict("La tabla cambió. Vuelve a indexar.")
                    text = " ".join(table["values"])
                if projection.text[start:end] != text:
                    raise IndexConflict(
                        "El pasaje ya no coincide con su revisión. Vuelve a indexar."
                    )
                ranges = projection.ranges(start, end)
            else:
                ranges = [SourceRange(row["block_id"], start, end, text)]

            hits.append(
                {
                    "documento_id": row["document_id"],
                    "nombre": row["document_name"],
                    "revision_id": row["revision"],
                    "fragmento": row["ordinal"],
                    "bloque_id": ranges[0].bloque_id,
                    "pagina": number,
                    "inicio": ranges[0].inicio,
                    "fin": ranges[-1].fin,
                    "texto": ranges[0].texto if len(ranges) == 1 else text,
                    "rangos": ranges,
                    "similitud": -negative_score,
                    "proyeccion": projection,
                    "texto_contexto": text,
                    "inicio_compactado": start,
                    "tabla": table,
                }
            )
        return hits
