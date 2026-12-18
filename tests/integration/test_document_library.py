import hashlib
import io
import json
import sqlite3
import time
from dataclasses import replace
from pathlib import Path
from threading import Event
from urllib.error import URLError

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from consulta_documental.api import app as api
from consulta_documental.consultas import retrieval
from consulta_documental.consultas.vectors import DIMENSIONS
from consulta_documental.documentos.extraction import page_blocks
from consulta_documental.documentos.tables import locate_rows

ORIGINAL = (Path(__file__).resolve().parents[2] / "poc/pdf/circular-A.pdf").read_bytes()
SECOND = (Path(__file__).resolve().parents[2] / "poc/pdf/circular-B.pdf").read_bytes()
URL = "/api/v1/documents"


def client(app):
    return TestClient(app, base_url="http://127.0.0.1:8000")


def upload(http, content, name="circular.pdf", **kwargs):
    return http.post(URL, files={"file": (name, content, "application/pdf")}, **kwargs)


def wait_for_job(http, receipt):
    assert receipt.status_code == 202, receipt.text
    job_id = receipt.json()["trabajo_id"]
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        response = http.get(f"/api/v1/jobs/{job_id}")
        assert response.status_code == 200
        result = response.json()
        if result["estado"] in {"error", "extraido", "listo"}:
            return result
        time.sleep(0.01)
    pytest.fail("La ingestión no terminó.")


def make_pdf(*, encrypted=False, mixed=False):
    writer = PdfWriter(io.BytesIO(ORIGINAL) if mixed or encrypted else None)
    if not encrypted:
        writer.add_blank_page(width=300, height=300)
    else:
        writer.encrypt("contraseña")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_upload_preserves_original_and_reopens_page_provenance(tmp_path):
    """CA-01 y CA-03. El original y sus rangos sobreviven al reinicio."""
    with client(api.create_app(tmp_path)) as http:
        assert "Biblioteca documental" in http.get("/").text
        assert http.get("/web/biblioteca.js").status_code == 200
        assert http.get(URL).json() == []
        result = wait_for_job(http, upload(http, ORIGINAL, "..\\privado\\circular.pdf"))
        assert result["estado"] == "extraido"
        assert result["nombre"] == "circular.pdf"
        assert result["paginas"] == 3
        doc = f"{URL}/{result['id']}"
        initial = http.get(f"{doc}/representation").json()

    with client(api.create_app(tmp_path)) as http:
        assert http.get(URL).json() == [result]
        assert http.get(f"{doc}/original").content == ORIGINAL
        canonical = http.get(f"{doc}/representation").json()
        assert canonical == initial
        assert canonical["sha256"] == hashlib.sha256(ORIGINAL).hexdigest()
        page = canonical["pages"][0]
        assert page["number"] == page["blocks"][0]["page_number"] == 1
        assert any("Folio 41" in block["text"] for block in page["blocks"])
        markdown = http.get(f"{doc}/representation?format=markdown").text
        assert "## Página física 1" in markdown
        assert all(block["text"] in markdown for block in page["blocks"])


@pytest.mark.parametrize(
    ("kind", "reason"),
    [("encrypted", "cifrado"), ("no_text", "texto seleccionable"), ("corrupt", "dañado")],
)
def test_unreadable_pdf_is_rejected_after_inspection(tmp_path, kind, reason):
    """CA-02. Un PDF rechazado queda sin representación disponible."""
    content = (
        b"%PDF-1.7\n incompleto" if kind == "corrupt" else make_pdf(encrypted=kind == "encrypted")
    )
    with client(api.create_app(tmp_path)) as http:
        result = wait_for_job(http, upload(http, content))
        assert result["estado"] == "error"
        assert reason in result["error"]
        assert http.get(f"{URL}/{result['id']}/representation").status_code == 409


def test_mixed_page_omission_is_visible(tmp_path):
    """CA-02. Las páginas mixtas sin texto conservan su número físico."""
    with client(api.create_app(tmp_path)) as http:
        result = wait_for_job(http, upload(http, make_pdf(mixed=True)))
        assert result["paginas_sin_texto"] == [4]
        page = http.get(f"{URL}/{result['id']}/representation").json()["pages"][3]
        assert page == {"number": 4, "has_text": False, "blocks": []}


def test_page_limit_rejects_without_publishing_representation(tmp_path):
    with client(api.create_app(tmp_path, max_pages=2)) as http:
        result = wait_for_job(http, upload(http, ORIGINAL))
        assert result["estado"] == "error"
        assert "2 páginas" in result["error"]
        assert http.get(f"{URL}/{result['id']}/representation").status_code == 409


def test_invalid_extension_signature_size_and_origin_are_rejected(tmp_path):
    with client(api.create_app(tmp_path, max_bytes=50)) as http:
        assert upload(http, ORIGINAL, "circular.txt").status_code == 400
        assert upload(http, b"texto").status_code == 400
        assert upload(http, ORIGINAL).status_code == 413
        assert upload(http, ORIGINAL, headers={"Origin": "http://example.com"}).status_code == 403
        assert http.get(URL).json() == []


def test_single_worker_keeps_status_readable(tmp_path, monkeypatch):
    """CA-01 y CA-15. El estado se consulta mientras otra carga espera."""
    extract = api.extract_pages
    entered = Event()
    release = Event()

    def paused(*args):
        entered.set()
        if not release.wait(5):
            raise TimeoutError
        return extract(*args)

    monkeypatch.setattr(api, "extract_pages", paused)
    with client(api.create_app(tmp_path)) as http:
        try:
            first = upload(http, ORIGINAL)
            assert entered.wait(3)
            second = upload(http, ORIGINAL)
            assert second.status_code == 202
            docs = {doc["trabajo_id"]: doc for doc in http.get(URL).json()}
            assert docs[first.json()["trabajo_id"]]["estado"] == "procesando"
            assert docs[second.json()["trabajo_id"]]["estado"] == "en_cola"
        finally:
            release.set()
        assert wait_for_job(http, first)["estado"] == "extraido"
        assert wait_for_job(http, second)["estado"] == "extraido"


def test_health_reports_sqlite_and_ollama_independently(tmp_path, monkeypatch):
    """CA-10, diagnóstico inicial con Ollama indisponible."""
    monkeypatch.setattr(api.ollama, "diagnose", lambda: {"estado": "no_disponible"})
    with client(api.create_app(tmp_path)) as http:
        assert http.get("/api/v1/health").json() == {
            "sqlite": {"estado": "disponible"},
            "ollama": {"estado": "no_disponible"},
        }
        assert wait_for_job(http, upload(http, ORIGINAL))["estado"] == "extraido"


@pytest.fixture
def fake_embeddings(monkeypatch):
    remote = {"digest": "test-digest", "fail_on": None, "requests": [], "chat": None}

    def open_local(request, timeout):
        model = api.ollama.EMBEDDING_MODEL
        if request == "http://127.0.0.1:11434/api/tags":
            result = {"models": [{"name": model, "digest": remote["digest"]}]}
        elif getattr(request, "full_url", "") == "http://127.0.0.1:11434/api/chat":
            body = json.loads(request.data)
            if body["format"].get("title") == "SupportReview":
                supported = remote.get("supported", True)
                result = model_response("respuesta", "", [])
                result["message"]["content"] = json.dumps({"respaldo": supported})
            else:
                assert remote["chat"] is not None
                result = remote["chat"](body)
        else:
            assert request.full_url == "http://127.0.0.1:11434/api/embed"
            body = json.loads(request.data)
            assert body["model"] == model
            assert body["truncate"] is False
            assert len(body["input"]) <= retrieval.BATCH_SIZE
            remote["requests"].extend(body["input"])
            vectors = []
            for text in body["input"]:
                kind = remote["fail_on"]
                if kind and "Fresno" in text:
                    vectors.append(
                        {
                            "dimension": [1],
                            "zero": [0] * DIMENSIONS,
                            "nonfinite": [float("nan")] * DIMENSIONS,
                        }[kind]
                    )
                else:
                    vector = (
                        remote["vector"](text)
                        if "vector" in remote
                        else (
                            [1, 0] if ("ZAFIRO" in text or text.startswith("Instruct:")) else [0, 1]
                        )
                    )
                    vectors.append(vector + [0] * (DIMENSIONS - len(vector)))
            result = {"model": model, "embeddings": vectors, "prompt_eval_count": 12}
        return io.BytesIO(json.dumps(result).encode("utf-8"))

    monkeypatch.setattr(api.ollama.OPENER, "open", open_local)
    return remote


def find(http, *ids, top_k=1):
    return http.post(
        "/api/v1/search",
        json={
            "documentos": ids,
            "top_k": top_k,
            "pregunta": "¿Cuál es la clave de devolución?",
        },
    )


def test_top_k_applies_selection_before_ranking_and_survives_restart(tmp_path, fake_embeddings):
    """CA-04. B gana globalmente. A sigue encontrando sus pasajes aunque se excluya B."""
    with client(api.create_app(tmp_path)) as http:
        a = wait_for_job(http, upload(http, ORIGINAL))["id"]
        b = wait_for_job(http, upload(http, SECOND))["id"]
        assert find(http, a).status_code == 409
        assert not fake_embeddings["requests"]
        assert wait_for_job(http, http.post(f"{URL}/{a}/index"))["estado"] == "listo"
    with client(api.create_app(tmp_path, compact_pages=True)) as http:
        assert wait_for_job(http, http.post(f"{URL}/{b}/index"))["estado"] == "listo"
        for doc in (a, b):
            assert http.get(f"{URL}/{doc}/representation").status_code == 200

    with client(api.create_app(tmp_path)) as http:
        assert find(http, a, b).json()[0]["documento_id"] == b
        assert "ZAFIRO" in find(http, b).json()[0]["texto"]
        hit = find(http, a).json()[0]
        assert hit["documento_id"] == a and hit["similitud"] == 0
        original = http.get(f"{URL}/{a}/representation").json()
        assert hit["revision_id"] == original["revision_id"]
        blocks = original["pages"][hit["pagina"] - 1]["blocks"]
        block = next(item for item in blocks if item["id"] == hit["bloque_id"])
        start = block["start_offset"]
        assert hit["texto"] == block["text"][hit["inicio"] - start : hit["fin"] - start]
        assert any(text.startswith(api.ollama.QUERY_PREFIX) for text in fake_embeddings["requests"])
        fake_embeddings["digest"] = "new-digest"
        conflict = find(http, a, b)
        assert conflict.status_code == 409 and "Vuelve a indexar" in conflict.json()["detail"]
        assert wait_for_job(http, http.post(f"{URL}/{a}/index"))["estado"] == "listo"
        assert find(http, a).status_code == 200
        assert find(http, a, b).status_code == 409


@pytest.mark.parametrize("kind", ["dimension", "zero", "nonfinite"])
def test_failed_embedding_batch_never_publishes_partial_index(
    tmp_path, fake_embeddings, monkeypatch, kind
):
    """CA-05. Forzar un fallo tras al menos un lote válido y comprobar el reintento."""
    monkeypatch.setattr(retrieval, "BATCH_SIZE", 1)
    fake_embeddings["fail_on"] = kind
    with client(api.create_app(tmp_path)) as http:
        a = wait_for_job(http, upload(http, ORIGINAL))["id"]
        failed = wait_for_job(http, http.post(f"{URL}/{a}/index"))
        assert failed["estado"] == "extraido" and failed["error"]
        assert http.get(f"{URL}/{a}/representation").status_code == 200
        assert find(http, a).status_code == 409
        with sqlite3.connect(tmp_path / "biblioteca.sqlite3") as db:
            assert db.execute("SELECT count(*) FROM fragments").fetchone()[0] == 0
        fake_embeddings["fail_on"] = None
        assert wait_for_job(http, http.post(f"{URL}/{a}/index"))["estado"] == "listo"
        assert find(http, a).status_code == 200


def test_interrupted_index_can_be_retried_without_duplicates(tmp_path, fake_embeddings):
    """CA-12. Simula el estado persistido de una interrupción antes de publicar."""
    with client(api.create_app(tmp_path)) as http:
        a = wait_for_job(http, upload(http, ORIGINAL))["id"]
        assert wait_for_job(http, http.post(f"{URL}/{a}/index"))["estado"] == "listo"
        before = find(http, a, top_k=20).json()
    with sqlite3.connect(tmp_path / "biblioteca.sqlite3") as db:
        db.execute("UPDATE documents SET state='indexando' WHERE id=?", (a,))

    with client(api.create_app(tmp_path)) as http:
        assert http.get(URL).json()[0]["estado"] == "extraido"
        assert find(http, a).status_code == 409
        assert wait_for_job(http, http.post(f"{URL}/{a}/retry"))["estado"] == "listo"
        assert find(http, a, top_k=20).json() == before


QUESTION = "¿Cuál es la clave de devolución?"
QUOTE = "La clave de devolución es ZAFIRO-482."


def indexed_pdf(http, content, name):
    doc = wait_for_job(http, upload(http, content, name))["id"]
    assert wait_for_job(http, http.post(f"{URL}/{doc}/index"))["estado"] == "listo"
    return doc


def query_path(http, *documents):
    response = http.post("/api/v1/queries", json={"pregunta": QUESTION, "documentos": documents})
    assert response.status_code == 202, response.text
    return "/api/v1/queries/" + response.json()["consulta_id"]


def wait_for_query(http, path):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        response = http.get(path)
        assert response.status_code == 200, response.text
        assert response.headers["cache-control"] == "no-store"
        data = response.json()
        if data["estado"] in {"finalizada", "fallida"}:
            return data
        time.sleep(0.01)
    pytest.fail("La consulta no terminó.")


def model_response(state, answer, cites, done_reason="stop"):
    return {
        "model": "qwen3:8b",
        "done": True,
        "done_reason": done_reason,
        "prompt_eval_count": 180,
        "eval_count": 35,
        "message": {"content": json.dumps({"estado": state, "respuesta": answer, "citas": cites})},
    }


def test_compact_citation_projects_a_partial_quote_across_original_blocks(
    tmp_path, fake_embeddings, monkeypatch
):
    original_page = "Folio 81\n\n  La clave de   devolución\n\n es ZAFIRO-482. Vence en julio."
    excerpt = "clave de devolución es ZAFIRO-482."

    def extract(_path, revision, _limit):
        return [page_blocks("", revision, i) for i in (1, 2)] + [
            page_blocks(original_page, revision, 3)
        ]

    def chat(body):
        (source,) = json.loads(body["messages"][1]["content"])["fuentes"]
        assert source["texto"] == " ".join(original_page.split())
        return model_response(
            "respuesta", "La clave es ZAFIRO-482.", [{"id": source["id"], "texto": excerpt}]
        )

    monkeypatch.setattr(api, "extract_pages", extract)
    fake_embeddings["chat"] = chat
    with client(api.create_app(tmp_path, compact_pages=True)) as http:
        document = indexed_pdf(http, SECOND, "Circular compactada.pdf")
        path = query_path(http, document)
        completed = wait_for_query(http, path)
        (quote,) = completed["resultado"]["citas"]
        assert (quote["documento_id"], quote["pagina"], quote["texto"]) == (document, 3, excerpt)
        blocks = http.get(f"{URL}/{document}/representation").json()["pages"][2]["blocks"]
        assert [item["bloque_id"] for item in quote["rangos"]] == [b["id"] for b in blocks[1:]]
        assert [item["texto"] for item in quote["rangos"]] == [
            "clave de   devolución",
            "es ZAFIRO-482.",
        ]
        assert all(
            original_page[item["inicio"] : item["fin"]] == item["texto"] for item in quote["rangos"]
        )
        assert quote["inicio"] == original_page.index("clave")
        assert quote["fin"] == original_page.index(" Vence")
        assert quote["bloque_id"] == blocks[1]["id"]
        assert http.get(f"{URL}/{document}/original").content == SECOND


def test_selected_a_abstains_and_selected_b_cites_physical_page_three(tmp_path, fake_embeddings):
    """CA-04, CA-06, CA-07. Ejerce recuperación, contrato HTTP y resolución de citas."""
    expected = iter(("A", "B"))

    def chat(body):
        doc = next(expected)
        assert body["model"] == "qwen3:8b"
        assert body["stream"] is False and body["think"] is False
        prompt = json.loads(body["messages"][1]["content"])
        assert prompt["pregunta"] == QUESTION
        assert all(f"Circular {doc}" in source["texto"] for source in prompt["fuentes"])
        sources = [source for source in prompt["fuentes"] if QUOTE in source["texto"]]
        if doc == "A":
            assert sources == []
            return model_response(
                "insuficiente",
                "Falta el dato. Consulta otro PDF.",
                [
                    {"id": prompt["fuentes"][0]["id"], "texto": "Consulta otro PDF."},
                ],
            )
        assert len(sources) == 1
        return model_response(
            "respuesta",
            "La clave es ZAFIRO-482.",
            [
                {"id": sources[0]["id"], "texto": QUOTE},
            ],
        )

    fake_embeddings["chat"] = chat
    with client(api.create_app(tmp_path)) as http:
        a = indexed_pdf(http, ORIGINAL, "Circular A.pdf")
        b = indexed_pdf(http, SECOND, "Circular B.pdf")
        missing = wait_for_query(http, query_path(http, a))["resultado"]
        assert missing["estado"] == "insuficiente" and missing["citas"] == []
        assert "ZAFIRO-482" not in missing["respuesta"]
        path = query_path(http, b)
        completed = wait_for_query(http, path)
        result = completed["resultado"]
        assert result["estado"] == "respuesta" and "ZAFIRO-482" in result["respuesta"]
        (quote,) = result["citas"]
        assert (quote["documento_id"], quote["pagina"], quote["texto"]) == (b, 3, QUOTE)
        view = http.get(f"{URL}/{b}/representation").json()
        assert view["revision_id"] == quote["revision_id"]
        block = next(x for x in view["pages"][2]["blocks"] if x["id"] == quote["bloque_id"])
        start = block["start_offset"]
        assert block["text"][quote["inicio"] - start : quote["fin"] - start] == QUOTE
        assert http.get(f"{URL}/{b}/original").content == SECOND
        metrics = completed["metricas"]
        assert set(metrics["tiempos_ms"]) == {
            "cola",
            "procesamiento",
            "preparar_indice",
            "embedding",
            "recuperacion",
            "contexto",
            "generacion",
            "validacion",
        }
        assert all(value >= 0 for value in metrics["tiempos_ms"].values())
        assert metrics["contadores"] == {
            "tokens_embedding": 12,
            "intentos_generacion": 1,
            "tokens_entrada_generacion": 180,
            "tokens_salida_generacion": 35,
            "revision_intentos_generacion": 1,
            "revision_tokens_entrada_generacion": 180,
            "revision_tokens_salida_generacion": 35,
        }

        with sqlite3.connect(tmp_path / "biblioteca.sqlite3") as db:
            db.execute("UPDATE documents SET state='indexando' WHERE id=?", (b,))
        invalidated = http.get(path).json()
        assert invalidated["estado"] == "fallida" and "resultado" not in invalidated
        assert invalidated["error"]["codigo"] == "seleccion_cambio"


@pytest.mark.parametrize("problem", ["invented", "wrong_id", "truncated", "offline"])
def test_generation_errors_are_distinct_from_abstention(tmp_path, fake_embeddings, problem):
    """CA-06 y CA-10. La respuesta inválida nunca se publica."""

    def chat(body):
        if problem == "offline":
            raise URLError("Ollama stopped")
        return model_response(
            "respuesta",
            "La clave es ZAFIRO-482.",
            [
                {
                    "id": "S3" if problem == "wrong_id" else "S1",
                    "texto": "Texto inventado" if problem == "invented" else QUOTE,
                },
            ],
            done_reason="length" if problem == "truncated" else "stop",
        )

    fake_embeddings["chat"] = chat
    with client(api.create_app(tmp_path)) as http:
        b = indexed_pdf(http, SECOND, "Circular B.pdf")
        failed = wait_for_query(http, query_path(http, b))
        assert failed["estado"] == "fallida" and "resultado" not in failed
        assert failed["error"]["codigo"] == "generacion"
        fake_embeddings["chat"] = lambda body: model_response(
            "respuesta", QUOTE, [{"id": "S1", "texto": QUOTE}]
        )
        retried = wait_for_query(http, query_path(http, b))
        assert retried["resultado"]["citas"][0]["documento_id"] == b


@pytest.mark.parametrize("compact", [False, True])
def test_table_lookup_cites_header_and_named_row_in_original_blocks(
    tmp_path, fake_embeddings, monkeypatch, compact
):
    layout = "Planta     Tiempo (s)     Unidades\nPino       2,7            12\nRoble      1,4            22"
    original = "\n\n".join(layout.split())

    def extract(_path, revision, _limit):
        page = page_blocks(original, revision, 2)
        return [page_blocks("", revision, 1), replace(page, rows=locate_rows(layout, original))]

    def choose(body):
        table = json.loads(body["messages"][1]["content"])["fuentes"][0]
        assert table["texto"] == "Roble 1,4 22"
        assert table["encabezado"] == "Planta Tiempo (s) Unidades"
        assert table["celdas"]["Tiempo (s)"] == "1,4"
        response = model_response("respuesta", "", [])
        response["message"]["content"] = '{"columnas":["Planta","Tiempo (s)"]}'
        return response

    monkeypatch.setattr(api, "extract_pages", extract)
    fake_embeddings["chat"] = choose
    with client(api.create_app(tmp_path, compact_pages=compact)) as http:
        doc = indexed_pdf(http, SECOND, "Tabla.pdf")
    with client(api.create_app(tmp_path)) as http:
        body = {"documentos": [doc], "pregunta": "¿Cuál es el tiempo de Roble en la tabla?"}
        receipt = http.post("/api/v1/queries", json=body).json()
        job = wait_for_query(http, "/api/v1/queries/" + receipt["consulta_id"])
        answer = job["resultado"]
        assert "Roble — Tiempo (s): 1,4" in answer["respuesta"]
        (citation,) = answer["citas"]
        assert citation["pagina"] == 2
        assert citation["texto"] == "Planta Tiempo (s) Unidades\nRoble 1,4 22"
        assert [original[s["inicio"] : s["fin"]] for s in citation["rangos"]] == citation[
            "texto"
        ].split()

        def choose_wrong_column(body):
            response = choose(body)
            response["message"]["content"] = '{"columnas":["Unidades"]}'
            return response

        fake_embeddings["chat"] = choose_wrong_column
        receipt = http.post("/api/v1/queries", json=body).json()
        failed = wait_for_query(http, "/api/v1/queries/" + receipt["consulta_id"])
        assert failed["estado"] == "fallida" and "resultado" not in failed
        assert failed["error"]["codigo"] == "generacion"


def test_dated_context_and_semantic_review_prevent_unsupported_publication(
    tmp_path, fake_embeddings, monkeypatch
):
    original = "Acta del 14 de agosto de 2026\nEl código de ingreso es ZAFIRO-482."
    calls = []

    def extract(_path, revision, _limit):
        return [page_blocks(original, revision, 1)]

    def chat(body):
        calls.append(body)
        prompt = json.loads(body["messages"][1]["content"])
        if body["format"].get("title") == "EvidenceAnswer":
            evidence = next(iter(prompt["pasajes"]))
            response = model_response("respuesta", "", [])
            response["message"]["content"] = json.dumps(
                {
                    "estado": "respuesta",
                    "respuesta": "El código es ZAFIRO-482.",
                    "evidencia": [evidence],
                }
            )
            return response
        cite = {"id": prompt["fuentes"][0]["id"], "texto": "El código de ingreso es ZAFIRO-482."}
        return model_response("respuesta", "El código es ZAFIRO-482.", [cite])

    monkeypatch.setattr(api, "extract_pages", extract)
    fake_embeddings["chat"] = chat
    with client(api.create_app(tmp_path)) as http:
        doc = indexed_pdf(http, SECOND, "Acta.pdf")

        def ask(day):
            body = {
                "documentos": [doc],
                "pregunta": f"¿Cuál es el código del {day} de agosto de 2026?",
            }
            receipt = http.post("/api/v1/queries", json=body).json()
            return wait_for_query(http, "/api/v1/queries/" + receipt["consulta_id"])["resultado"]

        assert ask(15)["estado"] == "insuficiente"
        assert not calls
        answer = ask(14)
        assert answer["estado"] == "respuesta"
        assert answer["citas"][0]["texto"] == original
        fake_embeddings["supported"] = False
        answer = ask(14)
        assert answer["estado"] == "insuficiente" and answer["citas"] == []


def test_bad_quote_retries_with_sent_references_and_still_validates_the_answer(
    tmp_path, fake_embeddings
):
    calls = []

    def chat(body):
        prompt = json.loads(body["messages"][1]["content"])
        title = body["format"].get("title")
        calls.append(title)
        if title != "EvidenceAnswer":
            return model_response("respuesta", QUOTE, [{"id": "S1", "texto": "No es literal."}])
        identifier = next(key for key, excerpt in prompt["pasajes"].items() if QUOTE in excerpt)
        response = model_response("respuesta", "", [])
        response["message"]["content"] = json.dumps(
            {
                "estado": "respuesta",
                "respuesta": QUOTE,
                "evidencia": [identifier],
            }
        )
        return response

    fake_embeddings["chat"] = chat
    with client(api.create_app(tmp_path)) as http:
        doc = indexed_pdf(http, SECOND, "Circular B.pdf")
        result = wait_for_query(http, query_path(http, doc))["resultado"]
    assert calls == ["ModelAnswer", "EvidenceAnswer"]
    assert result["respuesta"] == QUOTE
    (quote,) = result["citas"]
    assert quote["id"] == "S1" and quote["pagina"] == 3 and QUOTE in quote["texto"]


def test_compound_question_recovers_each_part_within_the_selected_revisions(
    tmp_path, fake_embeddings, monkeypatch
):
    archive = "La coordinadora del archivo autoriza las devoluciones."
    inspection = "La inspección de ductos se aplaza para proteger al personal."
    similar = "La inspección de ductos se realiza en el taller."
    excluded = "El director autoriza las devoluciones."
    originals = iter([[archive], [inspection, similar], [excluded]])
    question = "¿Quién autoriza las devoluciones y por qué podrían aplazar la inspección de ductos?"
    global_vector = [0, 1, 0]

    def extract(_path, revision, _limit):
        return [page_blocks(text, revision, page) for page, text in enumerate(next(originals), 1)]

    def vector(text):
        if text.startswith("Instruct:"):
            if text.endswith(question):
                return global_vector
            return [1, 0, 0] if text.endswith("¿Quién autoriza las devoluciones?") else [0, 1, 0]
        return {
            archive: [0.8, 0, 0.6],
            inspection: [0, 0.8, 0.6],
            similar: [0, 1, 0],
            excluded: [1, 0, 0],
        }[text]

    def chat(body):
        sources = json.loads(body["messages"][1]["content"])["fuentes"]
        quotes = {source["texto"]: source for source in sources}
        assert excluded not in quotes
        if archive not in quotes:
            return model_response("insuficiente", "", [])
        assert set(quotes) == {archive, inspection}
        if global_vector[0]:
            assert sources[0]["texto"] == inspection
            assert "Responde las dos preguntas" not in body["messages"][0]["content"]
        return model_response(
            "respuesta",
            "Autoriza la coordinadora y el aplazamiento protege al personal.",
            [quotes[archive], quotes[inspection]],
        )

    monkeypatch.setattr(api, "extract_pages", extract)
    fake_embeddings.update(vector=vector, chat=chat)
    with client(api.create_app(tmp_path)) as http:
        a = indexed_pdf(http, ORIGINAL, "Archivo.pdf")
        b = indexed_pdf(http, SECOND, "Taller.pdf")
        indexed_pdf(http, ORIGINAL, "Excluido.pdf")
        body = {"pregunta": question, "documentos": [a, b]}
        global_search = http.post("/api/v1/search", json=body).json()
        assert [hit["documento_id"] for hit in global_search] == [b, b]
        receipt = http.post("/api/v1/queries", json=body).json()
        answer = wait_for_query(http, "/api/v1/queries/" + receipt["consulta_id"])["resultado"]
        assert answer["estado"] == "respuesta"
        assert {cite["documento_id"] for cite in answer["citas"]} == {a, b}
        receipt = http.post("/api/v1/queries", json=body | {"documentos": [b]}).json()
        answer = wait_for_query(http, "/api/v1/queries/" + receipt["consulta_id"])["resultado"]
        assert answer["estado"] == "insuficiente" and answer["citas"] == []

        global_vector[:] = [0.68, 0.8, 0.6]
        receipt = http.post("/api/v1/queries", json=body).json()
        answer = wait_for_query(http, "/api/v1/queries/" + receipt["consulta_id"])["resultado"]
        assert answer["estado"] == "respuesta"


def wait_for_deletion(http, job_id):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        response = http.get(f"/api/v1/jobs/{job_id}")
        assert response.status_code == 200
        status = response.json()
        if status["estado"] in {"eliminado", "error_borrado"}:
            return status
        time.sleep(0.01)
    pytest.fail("El trabajo de borrado no terminó.")


def test_retirement_invalidates_past_and_running_citations_and_survives_restart(
    tmp_path, fake_embeddings
):
    """CA-11. Dos PDF con el mismo nombre se gestionan y retiran por ID."""
    entered = Event()
    release = Event()
    supported = 0

    def chat(body):
        nonlocal supported
        sources = json.loads(body["messages"][1]["content"])["fuentes"]
        source = next((item for item in sources if QUOTE in item["texto"]), None)
        if source is None:
            return model_response("insuficiente", "Falta el dato.", [])
        supported += 1
        if supported == 2:
            entered.set()
            assert release.wait(5)
        return model_response(
            "respuesta",
            "La clave es ZAFIRO-482.",
            [
                {"id": source["id"], "texto": QUOTE},
            ],
        )

    fake_embeddings["chat"] = chat
    with client(api.create_app(tmp_path)) as http:
        a = indexed_pdf(http, ORIGINAL, "circular.pdf")
        b = indexed_pdf(http, SECOND, "circular.pdf")
        old_query = query_path(http, b)
        assert wait_for_query(http, old_query)["resultado"]["citas"][0]["documento_id"] == b
        assert http.get(f"{URL}/{a}/original").content == ORIGINAL
        pending_query = query_path(http, b)
        try:
            assert entered.wait(3)
            deletion = http.delete(f"{URL}/{b}")
            assert deletion.status_code == 202
            assert http.delete(f"{URL}/{b}").json() == deletion.json()
            assert http.get(f"{URL}/{b}/original").status_code == 410
            assert http.get(f"{URL}/{b}/representation").status_code == 410
            assert (
                http.post(
                    "/api/v1/queries", json={"pregunta": QUESTION, "documentos": [b]}
                ).status_code
                == 409
            )
            assert (tmp_path / "originals" / f"{b}.pdf").is_file()
            for query in (old_query, pending_query):
                result = http.get(query).json()
                assert result["estado"] == "fallida" and "resultado" not in result
        finally:
            release.set()
        assert wait_for_deletion(http, deletion.json()["trabajo_id"])["estado"] == "eliminado"
        assert http.get(f"{URL}/{b}/original").status_code == 404
        assert http.get(pending_query).json()["estado"] == "fallida"

    with client(api.create_app(tmp_path)) as http:
        job_id = deletion.json()["trabajo_id"]
        assert http.get(f"/api/v1/jobs/{job_id}").json()["estado"] == "eliminado"
        assert not (tmp_path / "originals" / f"{b}.pdf").exists()
        assert [d["id"] for d in http.get(URL).json()] == [a]
        assert find(http, a).status_code == 200
        with sqlite3.connect(tmp_path / "biblioteca.sqlite3") as db:
            assert (
                db.execute("SELECT count(*) FROM fragments WHERE document_id = ?", (b,)).fetchone()[
                    0
                ]
                == 0
            )
            assert (
                db.execute(
                    "SELECT count(*) FROM vector_indexes WHERE document_id = ?", (b,)
                ).fetchone()[0]
                == 0
            )


def test_failed_removal_stays_unavailable_and_retries(tmp_path, monkeypatch):
    real_remove = api.Library.remove_original_and_index
    blocked = True

    def remove(library, identifier):
        if blocked:
            raise PermissionError
        real_remove(library, identifier)

    monkeypatch.setattr(api.Library, "remove_original_and_index", remove)
    with client(api.create_app(tmp_path)) as http:
        doc = wait_for_job(http, upload(http, ORIGINAL))["id"]
        deletion = http.delete(f"{URL}/{doc}")
        assert deletion.status_code == 202
        job_id = deletion.json()["trabajo_id"]
        assert wait_for_deletion(http, job_id)["estado"] == "error_borrado"
        assert http.get(f"{URL}/{doc}/original").status_code == 410
        assert (tmp_path / "originals" / f"{doc}.pdf").exists()
        blocked = False
        assert http.post(f"{URL}/{doc}/retry").status_code == 202
        assert wait_for_deletion(http, job_id)["estado"] == "eliminado"


def test_restart_finishes_queued_deletion_even_if_file_was_removed(tmp_path):
    with client(api.create_app(tmp_path)) as http:
        status = wait_for_job(http, upload(http, ORIGINAL))
    doc = status["id"]
    with sqlite3.connect(tmp_path / "biblioteca.sqlite3") as db:
        db.execute("UPDATE documents SET state='retirando' WHERE id=?", (doc,))
    (tmp_path / "originals" / f"{doc}.pdf").unlink()

    with client(api.create_app(tmp_path)) as http:
        assert wait_for_deletion(http, status["trabajo_id"])["estado"] == "eliminado"
        assert http.get(URL).json() == []


def test_retry_uses_original_after_transient_extraction_failure(tmp_path, monkeypatch):
    real_extract = api.extract_pages
    blocked = True

    def extract(*args):
        if blocked:
            raise OSError
        return real_extract(*args)

    monkeypatch.setattr(api, "extract_pages", extract)
    with client(api.create_app(tmp_path)) as http:
        failed = wait_for_job(http, upload(http, ORIGINAL))
        assert failed["estado"] == "error"
        doc = failed["id"]
        blocked = False
        complete = wait_for_job(http, http.post(f"{URL}/{doc}/retry"))
        assert complete["id"] == doc and complete["trabajo_id"] == failed["trabajo_id"]
        assert complete["estado"] == "extraido"
        assert http.get(f"{URL}/{doc}/original").content == ORIGINAL


def test_extraction_cannot_publish_a_document_being_deleted(tmp_path, monkeypatch):
    real_extract = api.extract_pages
    entered = Event()
    release = Event()
    cleaning = Event()
    allow_cleanup = Event()
    real_remove = api.Library.remove_original_and_index

    def extract(*args):
        entered.set()
        assert release.wait(5)
        return real_extract(*args)

    def remove(library, identifier):
        cleaning.set()
        assert allow_cleanup.wait(5)
        real_remove(library, identifier)

    monkeypatch.setattr(api, "extract_pages", extract)
    monkeypatch.setattr(api.Library, "remove_original_and_index", remove)
    with client(api.create_app(tmp_path)) as http:
        try:
            receipt = upload(http, ORIGINAL).json()
            assert entered.wait(3)
            doc = receipt["documento_id"]
            assert http.delete(f"{URL}/{doc}").status_code == 202
            release.set()
            assert cleaning.wait(3)
            assert http.get(URL).json()[0]["estado"] == "retirando"
            assert http.get(f"{URL}/{doc}/representation").status_code == 410
        finally:
            release.set()
            allow_cleanup.set()
        assert wait_for_deletion(http, receipt["trabajo_id"])["estado"] == "eliminado"
