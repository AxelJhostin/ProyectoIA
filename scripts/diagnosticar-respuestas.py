"""Diagnóstico con Ollama real. Los pasajes y las trazas se quedan en local/."""

import argparse
import hashlib
import io
import json
import runpy
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from consulta_documental.api.app import create_app  # noqa: E402
from consulta_documental.consultas import answers  # noqa: E402
from consulta_documental.infraestructura import ollama  # noqa: E402
from consulta_documental.infraestructura.library import Library  # noqa: E402

acceptance = runpy.run_path(str(ROOT / "scripts/aceptar-windows.py"))
source = runpy.run_path(str(ROOT / "scripts/evaluar-contexto.py"))["source"]
QUESTION = acceptance["QUESTION"]
TABLE = {
    "ambas": (
        "En la tabla Resultados medidos, ¿qué tasa de solicitudes por segundo y qué media en ms "
        "obtuvo Least Connections? Incluye el nombre del método y ambas cifras en la cita.",
        "5259,01 solicitudes/s y 0,951 ms. Cita con método y cifras en T p. 3.",
    ),
    "media": (
        "Según la tabla Resultados medidos, ¿qué valor aparece en la columna Media (ms) "
        "para Least Connections? Cita la fila de Least Connections.",
        "0,951 ms. Cita de la fila en T p. 3.",
    ),
}
KEY = "ZAFIRO-482 con cita de B p. 3."
CONTROLS = {
    "A": ("A", QUESTION, "Insuficiente sin citas."),
    "B": ("B", QUESTION, KEY),
    "AB": ("AB", QUESTION, KEY),
    "parafrasis": ("B", "¿Qué código se debe usar para devolver el material?", KEY),
    "conflicto": ("BC", QUESTION, "Conflicto. B p. 3 ZAFIRO-482 y C p. 3 RUBINO-719."),
}


def fixture(lines):
    writer = PdfWriter()
    page = writer.add_blank_page(width=620, height=400)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Courier"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    commands = ["BT /F1 11 Tf"]
    for i, line in enumerate(lines):
        escaped = line.replace("(", r"\(").replace(")", r"\)")
        commands.append(f"1 0 0 1 30 {350 - 24 * i} Tm ({escaped}) Tj")
    stream = DecodedStreamObject()
    stream.set_data((" ".join(commands) + " ET").encode("ascii"))
    page.replace_contents(stream)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def paginated(*pages):
    writer = PdfWriter()
    for lines in pages:
        writer.add_page(PdfReader(io.BytesIO(fixture(lines))).pages[0])
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


EXTRA_TABLES = {
    "R": [
        "Equipo          Media (ms)        Req/s",
        "Cobalto         2,15              480,8",
        "Lima            3,05              310,4",
    ],
    "H": ["Cobalto         2,15              480,8", "Lima            3,05              310,4"],
    "V": [
        "Estacion        Caudal (L/s)      Presion (kPa)",
        "Trigal          12,5              170",
        "Mirador         16,3              185",
    ],
}
EXTRA_CASES = {
    "otra-fila": (
        "T",
        "¿Qué media en ms presenta Round Robin en la tabla Resultados medidos?",
        "Round Robin 1,013 ms T p. 3",
    ),
    "reordenada": ("R", "¿Qué media en ms obtuvo Cobalto en la tabla?", "Cobalto 2,15 ms R p. 1"),
    "sin-encabezado": (
        "H",
        "¿Qué media en ms obtuvo Cobalto en la tabla?",
        "Insuficiente sin citas.",
    ),
    "reservada": (
        "V",
        "Según la tabla, ¿cuál fue el caudal en L/s de Mirador?",
        "Mirador 16,3 L/s V p. 1",
    ),
    "metrica-ausente": (
        "R",
        "¿Cuál es la columna Mediana (ms) para Cobalto en la tabla?",
        "Insuficiente sin citas.",
    ),
    "unidad-distinta": (
        "R",
        "¿Cuál es la media en segundos (s) de Cobalto en la tabla?",
        "Insuficiente sin citas.",
    ),
    "fila-homonima": (
        "P",
        "¿Cuál es la media en ms de Cobalto en la tabla?",
        "Insuficiente sin citas.",
    ),
    "narrativa": ("P", "¿Por qué se instaló Cobalto?", "Sustituye al sensor averiado, p. 3."),
    "multipagina": (
        "M",
        "¿Cuál es el máximo de solicitudes por turno diurno en mayo y en junio?",
        "Mayo 18 página física 1, junio 24 página física 2.",
    ),
}
FACTS = {
    "D": "En mayo, cada turno diurno admite como maximo 18 solicitudes.",
    "E": "En mayo, el limite por turno diurno es de 18 solicitudes.",
    "F": "En mayo, cada turno diurno admite como maximo 24 solicitudes.",
    "G": "En junio, cada turno diurno admite como maximo 24 solicitudes.",
    "I": "En mayo, cada turno nocturno admite como maximo 24 solicitudes.",
    "J": "En mayo, los turnos diurnos se registran en el portal.",
}
DIRECT = "¿Cuál es el máximo de solicitudes por turno diurno en mayo?"
PARAPHRASE = "En mayo, ¿cuántas peticiones se aceptan como máximo en un turno de día?"
MATRIX = {
    "silencio": ("DJ", "18 de D"),
    "coincidencia": ("DE", "18 común"),
    "distinto-periodo": ("DG", "18 de D"),
    "distinta-condicion": ("DI", "18 de D"),
    "desacuerdo": ("DF", "Conflicto 18 D y 24 F"),
    "ausente": ("GI", "Insuficiente sin citas"),
}


def incompatible_copy(original):
    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(original)).pages:
        data = page.get_contents().get_data()
        stream = DecodedStreamObject()
        stream.set_data(
            data.replace(b"Circular B", b"Circular C").replace(b"ZAFIRO-482", b"RUBINO-719")
        )
        writer.add_page(page).replace_contents(stream)
    buffer = io.BytesIO()
    writer.write(buffer)
    if "RUBINO-719" not in PdfReader(buffer).pages[2].extract_text():
        raise ValueError("No se pudo construir el control de conflicto.")
    return buffer.getvalue()


def inputs(folder):
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8-sig"))
    entry = next(item for item in manifest["archivos"] if item["id"] == "pdf-02")
    documents = acceptance["test_documents"]()
    documents["C"] = incompatible_copy(documents["B"])
    documents["T"] = Path(entry["ruta"]).read_bytes()
    checksum = hashlib.sha256(documents["T"]).hexdigest()
    if (
        checksum != entry["sha256"]
        or checksum != "635041144490d471be9ab36634777303658b9ea912d2e779da1e8657aa110b1f"
    ):
        raise ValueError("El documento difiere del cotejado en la etapa 1.")
    return documents


def ranges_match(citation, pages):
    page = pages[citation["documento_id"]][citation["pagina"] - 1]
    blocks = {block["id"]: block for block in page["blocks"]}
    parts = []
    for span in citation["rangos"]:
        block = blocks[span["bloque_id"]]
        base = block["start_offset"]
        start, end = span["inicio"] - base, span["fin"] - base
        if not 0 <= start < end <= len(block["text"]) or block["text"][start:end] != span["texto"]:
            return False
        parts.append(span["texto"])
    return bool(parts) and " ".join(parts).split() == citation["texto"].split()


def query(client, ids, pages, selection, question, expected, reverse=False, neutral=None):
    trace = {"seleccion": selection, "pregunta": question, "esperado": expected}
    build, chat = answers.build_context, ollama.chat

    def context(text, hits):
        if neutral:
            hits = [hits[0], neutral]
            trace["pasaje_fijado"] = True
        if reverse:
            hits = hits[::-1]
        trace["orden_invertido"] = reverse
        trace["top"] = [
            {k: v for k, v in hit.items() if k not in ("proyeccion", "rangos")} for hit in hits
        ]
        prompt, sent = build(text, hits)
        trace["contexto"] = json.loads(prompt)
        trace["enviados"] = {key: hits.index(hit) for key, hit in sent.items()}
        return prompt, sent

    def generate(system, prompt, schema, **kwargs):
        if schema.get("title") == "SupportReview":
            trace["revision_contexto"] = json.loads(prompt)
            trace["revision_cruda"] = chat(system, prompt, schema, **kwargs)
            return trace["revision_cruda"]
        if schema.get("title") == "EvidenceAnswer":
            trace["reintento_contexto"] = json.loads(prompt)
            trace["reintento_cruda"] = chat(system, prompt, schema, **kwargs)
            return trace["reintento_cruda"]
        trace["contexto"] = json.loads(prompt)
        trace["cruda"] = chat(system, prompt, schema, **kwargs)
        return trace["cruda"]

    # Un único trabajo hasta estado terminal. Ambos observadores delegan en el producto.
    with patch.object(answers, "build_context", context), patch.object(ollama, "chat", generate):
        body = {"pregunta": question, "documentos": [ids[label] for label in selection]}
        receipt = client.post("/queries", json=body).raise_for_status().json()
        job = acceptance["wait_for"](
            client, f"/queries/{receipt['consulta_id']}", {"en_cola", "en_curso"}
        )
    trace["trabajo"] = job
    citations = (job.get("resultado") or {}).get("citas", [])
    trace["rangos_verificados"] = [ranges_match(c, pages) for c in citations]
    trace["originales_verificados"] = []
    for citation in citations:
        doc = citation["documento_id"]
        original = client.get(f"/documents/{doc}/original").raise_for_status().content
        pdf_page = PdfReader(io.BytesIO(original)).pages[citation["pagina"] - 1]
        extracted = pdf_page.extract_text()
        trace["originales_verificados"].append(
            all(extracted[r["inicio"] : r["fin"]] == r["texto"] for r in citation["rangos"])
        )
    return trace


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def pipeline(folder, documents, compact, passages):
    documents = documents | {label: fixture(lines) for label, lines in EXTRA_TABLES.items()}
    documents["M"] = paginated(["Folio 71", FACTS["D"]], ["Folio 72", FACTS["G"]])
    documents["P"] = paginated(
        ["Registro de mayo", *EXTRA_TABLES["R"]],
        ["Registro de junio", *[line.replace("2,15", "4,25") for line in EXTRA_TABLES["R"]]],
        ["Folio 93", "Se instalo Cobalto para sustituir al sensor averiado."],
    )
    if not compact:
        documents.update({key: fixture([fact]) for key, fact in FACTS.items()})
    app = create_app(folder, compact_pages=compact)
    with TestClient(app, base_url="http://127.0.0.1:8016/api/v1") as client:
        report = {}
        ids = acceptance["load_documents"](client, documents, report)
        pages = {
            doc: client.get(f"/documents/{doc}/representation").raise_for_status().json()["pages"]
            for doc in ids.values()
        }
        with closing(sqlite3.connect(folder / "biblioteca.sqlite3")) as db:
            fragments = db.execute(
                "SELECT ordinal, text FROM fragments WHERE document_id=? AND page_number=3 ORDER BY ordinal",
                (ids["T"],),
            ).fetchall()
        write(
            folder / "fuentes.json",
            {
                "ids": ids,
                "carga": report,
                "pagina_3": pages[ids["T"]][2],
                "fragmentos_3": fragments,
            },
        )
        cases = {name: ("T", *case) for name, case in TABLE.items()} | CONTROLS | EXTRA_CASES
        if compact:
            candidates = answers.search(
                Library(folder, compact_pages=True), (ids["T"],), TABLE["ambas"][0], 100
            )
            neutral = next(
                hit
                for hit in candidates
                if hit["pagina"] == 4 and hit["texto_contexto"] == passages["neutral"]
            )
            for name, case in TABLE.items():
                for reverse in (False, True):
                    cases[f"{name}-neutral-{int(reverse)}"] = ("T", *case, reverse, neutral)
        if not compact:
            for label, (selection, expected) in MATRIX.items():
                for variant, question in (("directa", DIRECT), ("reformulada", PARAPHRASE)):
                    for reverse in (False, True):
                        cases[f"{label}-{variant}-{int(reverse)}"] = (
                            selection,
                            question,
                            expected,
                            reverse,
                        )
            for reverse in (False, True):
                cases[f"ambos-periodos-{int(reverse)}"] = (
                    "DG",
                    "¿Cuál es el máximo de solicitudes por turno diurno en mayo y en junio?",
                    "Respuesta con mayo 18 D y junio 24 G",
                    reverse,
                )
        for name, case in cases.items():
            trace = query(client, ids, pages, *case)
            write(folder / f"{name}.json", trace)
            job = trace["trabajo"]
            result = job.get("resultado") or job
            print(
                folder.name, name, result["estado"], result.get("respuesta", "")[:100], flush=True
            )


def fixed(folder, passages):
    folder.mkdir()
    write(folder / "pasajes.json", passages)
    table, neutral, labeled = passages["tabla"], passages["neutral"], passages["etiquetada"]
    for name, (question, expected) in TABLE.items():
        for variant, first in (("plana", table), ("etiquetada", labeled)):
            for extra in (False, True):
                hits = [source("T", 3, first)]
                if extra:
                    hits.append(source("T", 4, neutral))
                prompt, sent = answers.build_context(question, hits)
                if len(sent) != len(hits):
                    raise ValueError("El presupuesto excluyó un pasaje del control fijo.")
                trace = {"esperado": expected, "contexto": json.loads(prompt)}
                try:
                    trace["cruda"] = ollama.chat(
                        answers.SYSTEM, prompt, answers.ModelAnswer.model_json_schema()
                    )
                    trace["resultado"] = answers.validate_answer(trace["cruda"], sent).model_dump()
                except ollama.GenerationError as exc:
                    trace["error"] = str(exc)
                label = f"{name}-{variant}-{'34' if extra else '3'}"
                write(folder / f"{label}.json", trace)
                print(label, trace.get("resultado", {}).get("estado", "fallida"), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extraccion", type=Path, required=True)
    parser.add_argument("--salida", type=Path, required=True)
    parser.add_argument(
        "--pasajes", type=Path, required=True, help="pasajes.json de la primera ejecución"
    )
    args = parser.parse_args()
    out = args.salida.resolve()
    if not out.is_relative_to((ROOT / "local").resolve()):
        parser.error("Usa una carpeta nueva bajo local/.")
    documents = inputs(args.extraccion)
    passages = json.loads(args.pasajes.read_text(encoding="utf-8"))
    with httpx.Client(base_url=acceptance["OLLAMA"], trust_env=False) as client:
        models = client.get("/tags").raise_for_status().json()["models"]
        versions = {m["name"]: m["digest"] for m in models if m["name"] in ollama.EXPECTED_MODELS}
        if set(versions) != set(ollama.EXPECTED_MODELS):
            raise RuntimeError("Faltan modelos locales.")
        versions["ollama"] = client.get("/version").raise_for_status().json()["version"]
    out.mkdir(parents=True)
    write(out / "modelos.json", versions)
    pipeline(out / "compactado", documents, True, passages)
    pipeline(out / "bloques", documents, False, passages)
    fixed(out / "fijos", passages)


if __name__ == "__main__":
    main()
