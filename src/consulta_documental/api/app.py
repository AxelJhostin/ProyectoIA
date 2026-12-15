"""HTTP entry point for the local library, retrieval and answers."""

import json
import logging
import os
import sqlite3
from asyncio import wrap_future
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.middleware.trustedhost import TrustedHostMiddleware

from consulta_documental.consultas.answers import Answer, check_scope, generate_answer
from consulta_documental.consultas.metrics import QueryMetrics
from consulta_documental.consultas.retrieval import index_document, search
from consulta_documental.documentos.extraction import InvalidPdf, extract_pages, to_markdown
from consulta_documental.documentos.provenance import SourceRange
from consulta_documental.infraestructura import ollama
from consulta_documental.infraestructura.library import (
    UNAVAILABLE_STATES,
    IndexConflict,
    Library,
    UploadTooLarge,
)

ROOT = Path(__file__).resolve().parents[3]
LOGGER = logging.getLogger(__name__)
QUERY_TTL = 20 * 60
QUERY_LIMIT = 32


class DocumentStatus(BaseModel):
    id: str
    nombre: str
    estado: Literal[
        "en_cola",
        "procesando",
        "extraido",
        "indice_en_cola",
        "indexando",
        "listo",
        "error",
        "retirando",
        "error_borrado",
    ]
    trabajo_id: str
    paginas: int
    paginas_sin_texto: list[int]
    error: str | None


class UploadReceipt(BaseModel):
    documento_id: str
    trabajo_id: str


class DeletedJob(BaseModel):
    estado: Literal["eliminado"]
    trabajo_id: str


class QueryRequest(BaseModel):
    pregunta: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]
    documentos: list[Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]] = Field(
        min_length=1, max_length=100
    )


class SearchRequest(QueryRequest):
    top_k: int = Field(default=2, ge=1, le=20, strict=True)


class SearchHit(BaseModel):
    documento_id: str
    revision_id: str
    fragmento: int
    bloque_id: str
    pagina: int
    inicio: int
    fin: int
    texto: str
    rangos: list[SourceRange]
    similitud: float


class QueryReceipt(BaseModel):
    consulta_id: str


class QueryProblem(BaseModel):
    codigo: str
    mensaje: str


class QueryTelemetry(BaseModel):
    tiempos_ms: dict[str, float]
    contadores: dict[str, int]


class QueryStatus(BaseModel):
    estado: Literal["en_cola", "en_curso", "finalizada", "fallida"]
    resultado: Answer | None = None
    error: QueryProblem | None = None
    metricas: QueryTelemetry | None = None


@dataclass
class QueryJob:
    scope: dict[str, str]
    future: Future[Answer]
    submitted: float
    metrics: QueryMetrics

    def expired(self, now: float) -> bool:
        return self.future.done() and now - self.submitted >= QUERY_TTL


def check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if (origin is not None and origin != str(request.base_url).rstrip("/")) or (
        request.headers.get("sec-fetch-site") == "cross-site"
    ):
        raise HTTPException(403, "Abre la biblioteca desde su dirección local.")


def process_document(library: Library, document: str, revision: str, max_pages: int) -> None:
    try:
        if not library.begin_extraction(document, revision):
            return
        library.complete(
            document, revision, extract_pages(library.original(document), revision, max_pages)
        )
    except InvalidPdf as exc:
        library.fail(document, revision, str(exc))
    except Exception:
        LOGGER.error("Fallo de extracción para el documento %s", document)
        library.fail(
            document,
            revision,
            "No se pudo extraer el documento. Comprueba el almacenamiento local.",
        )


def delete_document(library: Library, document: str) -> None:
    try:
        library.remove_original_and_index(document)
    except (OSError, sqlite3.Error):
        LOGGER.error("Fallo de borrado para el documento %s", document)
        library.fail_deletion(document)


def create_app(
    data_dir: Path | None = None,
    *,
    max_bytes: int = 20 * 1024**2,
    max_pages: int = 200,
    compact_pages: bool | None = None,
) -> FastAPI:
    default_dir = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ConsultaDocumental"
    if compact_pages is None:
        compact_pages = os.environ.get("CONSULTA_COMPACTAR_PAGINAS") == "1"
    library = Library(
        data_dir or Path(os.environ.get("CONSULTA_DATA_DIR", default_dir)),
        compact_pages=compact_pages,
    )
    queries: dict[str, QueryJob] = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        library.start()
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="pdf") as worker:
            app.state.worker = worker
            for identifier in library.pending_deletions():
                worker.submit(delete_document, library, identifier)
            yield

    app = FastAPI(title="Consulta documental", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    app.mount("/web", StaticFiles(directory=ROOT / "web"), name="web")

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(ROOT / "web" / "index.html")

    @app.get("/api/v1/health")
    def health():
        try:
            library.ping()
            database = {"estado": "disponible"}
        except sqlite3.Error:
            database = {"estado": "no_disponible", "mensaje": "Comprueba el almacenamiento local."}
        return {"sqlite": database, "ollama": ollama.diagnose()}

    @app.get("/api/v1/documents", response_model=list[DocumentStatus])
    def documents():
        return library.list_documents()

    @app.post("/api/v1/documents", status_code=202, response_model=UploadReceipt)
    async def upload(request: Request):
        check_origin(request)
        if request.headers.get("transfer-encoding"):
            raise HTTPException(411, "El envío debe indicar la longitud del archivo.")
        try:
            size = int(request.headers.get("content-length", "0"))
        except ValueError as exc:
            raise HTTPException(400, "La longitud de la petición no es válida.") from exc
        if size <= 0:
            raise HTTPException(411, "El envío debe indicar la longitud del archivo.")
        if size > max_bytes + 64 * 1024:
            raise HTTPException(413, "El PDF supera el tamaño permitido.")
        async with request.form(max_files=1, max_fields=0) as form:
            file = form.get("file")
            if not isinstance(file, UploadFile) or not file.filename:
                raise HTTPException(400, "Selecciona un PDF para cargar.")
            try:
                doc, job, revision = await run_in_threadpool(
                    library.save_upload, file.filename, file.file, max_bytes
                )
            except UploadTooLarge as exc:
                raise HTTPException(413, str(exc)) from exc
            except InvalidPdf as exc:
                raise HTTPException(400, str(exc)) from exc
            except (OSError, sqlite3.Error) as exc:
                LOGGER.error("Falló el almacenamiento de una carga local")
                raise HTTPException(
                    503, "Comprueba el acceso y espacio en el almacenamiento local."
                ) from exc
            app.state.worker.submit(process_document, library, doc, revision, max_pages)
        return {"documento_id": doc, "trabajo_id": job}

    @app.get("/api/v1/jobs/{identifier}", response_model=DocumentStatus | DeletedJob)
    def job(identifier: str):
        item = library.job(identifier)
        if item is None:
            raise HTTPException(404, "El trabajo no existe.")
        return item

    @app.post("/api/v1/documents/{identifier}/index", status_code=202, response_model=UploadReceipt)
    def index(identifier: str, request: Request):
        check_origin(request)
        document = library.queue_index(identifier)
        if document is None:
            if library.document(identifier) is None:
                raise HTTPException(404, "El documento no existe.")
            raise HTTPException(409, "El documento aún no puede indexarse o ya está en proceso.")
        app.state.worker.submit(index_document, library, document)
        return {"documento_id": identifier, "trabajo_id": document["job_id"]}

    @app.delete("/api/v1/documents/{identifier}", status_code=202, response_model=UploadReceipt)
    def retire(identifier: str, request: Request):
        check_origin(request)
        pending = library.queue_deletion(identifier)
        if pending is None:
            raise HTTPException(404, "El documento ya no está disponible.")
        job_id, new_job = pending
        if new_job:
            app.state.worker.submit(delete_document, library, identifier)
        return {"documento_id": identifier, "trabajo_id": job_id}

    @app.post("/api/v1/documents/{identifier}/retry", status_code=202, response_model=UploadReceipt)
    def retry(identifier: str, request: Request):
        check_origin(request)
        document = library.retry(identifier)
        if document is None:
            if library.document(identifier) is None:
                raise HTTPException(404, "El documento ya no está disponible.")
            raise HTTPException(409, "El documento no tiene un trabajo fallido para reintentar.")
        worker = app.state.worker
        if document["state"] == "en_cola":
            worker.submit(process_document, library, identifier, document["revision"], max_pages)
        elif document["state"] == "indice_en_cola":
            worker.submit(index_document, library, document)
        else:
            worker.submit(delete_document, library, identifier)
        return {"documento_id": identifier, "trabajo_id": document["job_id"]}

    @app.post("/api/v1/search", response_model=list[SearchHit])
    async def search_documents(query: SearchRequest, request: Request):
        check_origin(request)
        ids = tuple(dict.fromkeys(query.documentos))
        try:
            return await wrap_future(
                app.state.worker.submit(search, library, ids, query.pregunta, query.top_k)
            )
        except IndexConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except (ValueError, ollama.EmbeddingUnavailable) as exc:
            raise HTTPException(502, str(exc)) from exc
        except sqlite3.Error as exc:
            raise HTTPException(503, "No se pudo leer el índice local.") from exc

    @app.post("/api/v1/queries", status_code=202, response_model=QueryReceipt)
    async def submit_query(query: QueryRequest, request: Request):
        check_origin(request)
        ids = tuple(dict.fromkeys(query.documentos))
        try:
            scope = await run_in_threadpool(library.search_scope, ids)
        except IndexConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except sqlite3.Error as exc:
            raise HTTPException(503, "No se pudo leer el índice local.") from exc

        now = monotonic()
        for identifier in [key for key, job in queries.items() if job.expired(now)]:
            del queries[identifier]
        if len(queries) >= QUERY_LIMIT:
            completed = next((key for key, job in queries.items() if job.future.done()), None)
            if completed is None:
                raise HTTPException(503, "La cola de consultas está llena. Inténtalo más tarde.")
            del queries[completed]
        identifier = uuid4().hex
        metrics = QueryMetrics(submitted=now)
        future = app.state.worker.submit(generate_answer, library, scope, query.pregunta, metrics)
        queries[identifier] = QueryJob(scope, future, now, metrics)
        return {"consulta_id": identifier}

    @app.get(
        "/api/v1/queries/{identifier}", response_model=QueryStatus, response_model_exclude_none=True
    )
    async def query_status(identifier: str, response: Response):
        response.headers["Cache-Control"] = "no-store"
        job = queries.get(identifier)
        if job is None or job.expired(monotonic()):
            queries.pop(identifier, None)
            raise HTTPException(404, "La consulta no existe o ya caducó.")
        try:
            await run_in_threadpool(check_scope, library, job.scope)
            if not job.future.done():
                return QueryStatus(estado="en_curso" if job.future.running() else "en_cola")
            result = job.future.result()
        except IndexConflict as exc:
            job.future.cancel()
            issue = QueryProblem(codigo="seleccion_cambio", mensaje=str(exc))
        except ollama.EmbeddingUnavailable as exc:
            issue = QueryProblem(codigo="embeddings", mensaje=str(exc))
        except ollama.GenerationError as exc:
            issue = QueryProblem(codigo="generacion", mensaje=str(exc))
        except ValueError:
            issue = QueryProblem(
                codigo="contexto_o_embeddings",
                mensaje="No se pudo preparar el contexto. Revisa los documentos o acorta la pregunta.",
            )
        except Exception:
            LOGGER.error("Error al resolver la consulta %s", identifier)
            issue = QueryProblem(
                codigo="consulta", mensaje="No se pudo completar la consulta local."
            )
        else:
            return QueryStatus(
                estado="finalizada",
                resultado=result,
                metricas=QueryTelemetry(tiempos_ms=job.metrics.ms, contadores=job.metrics.usage),
            )
        telemetry = (
            QueryTelemetry(
                tiempos_ms=job.metrics.ms,
                contadores=job.metrics.usage,
            )
            if job.future.done()
            else None
        )
        return QueryStatus(estado="fallida", error=issue, metricas=telemetry)

    @app.get("/api/v1/documents/{identifier}/original")
    def original(identifier: str):
        row = library.document(identifier)
        if row is not None and row["state"] in UNAVAILABLE_STATES:
            raise HTTPException(410, "El PDF original ya no está disponible.")
        path = library.original(row["id"]) if row else None
        if path is None or not path.is_file():
            raise HTTPException(404, "El PDF original no está disponible.")
        return FileResponse(
            path,
            media_type="application/pdf",
            filename=row["name"],
            content_disposition_type="inline",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/v1/documents/{identifier}/representation")
    def representation(identifier: str, format: Literal["json", "markdown"] = "json"):
        row = library.document(identifier)
        if row is None:
            raise HTTPException(404, "El documento ya no está disponible.")
        if row["state"] in UNAVAILABLE_STATES:
            raise HTTPException(410, "La representación ya no está disponible.")
        if row["pages"] is None:
            raise HTTPException(
                409, "La representación estará disponible al completar la extracción."
            )
        pages = json.loads(row["pages"])
        for page in pages:
            page.pop("rows", None)
        if format == "markdown":
            return PlainTextResponse(to_markdown(pages))
        return {
            "schema_version": 1,
            "document_id": identifier,
            "revision_id": row["revision"],
            "sha256": row["sha256"],
            "pages": pages,
        }

    return app
