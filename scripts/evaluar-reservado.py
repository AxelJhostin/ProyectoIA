"""Run a frozen PDF evaluation against two isolated indexes using local Ollama."""

import argparse
import hashlib
import io
import json
import runpy
from contextlib import ExitStack
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from unicodedata import normalize

import httpx
from fastapi.testclient import TestClient
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
diagnostic = runpy.run_path(str(ROOT / "scripts/diagnosticar-respuestas.py"))
create_app = diagnostic["create_app"]
query = diagnostic["query"]
write = diagnostic["write"]
wait_for = diagnostic["acceptance"]["wait_for"]


def canonical(text: str) -> str:
    return " ".join(normalize("NFKC", text).casefold().split())


def covers(text: str, anchors: list[str]) -> bool:
    return all(canonical(anchor) in canonical(text) for anchor in anchors)


def verify(manifest_path: Path) -> tuple[dict, dict]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    documents = {}
    pages = {}
    for key, item in manifest["documentos"].items():
        original = (manifest_path.parent / item["archivo"]).read_bytes()
        if hashlib.sha256(original).hexdigest() != item["sha256"]:
            raise ValueError(f"El PDF {key} ya no coincide con el manifiesto.")
        documents[key] = original
        pages[key] = [page.extract_text() for page in PdfReader(io.BytesIO(original)).pages]
    case_ids = set()
    for case in manifest["casos"]:
        if case["id"] in case_ids:
            raise ValueError(f"ID de caso duplicado: {case['id']}")
        case_ids.add(case["id"])
        for ref in case["referencias"]:
            if ref["doc"] not in case["seleccion"] or not covers(
                pages[ref["doc"]][ref["page"] - 1], ref["anchors"]
            ):
                raise ValueError(f"El pasaje de referencia no coincide: {case['id']} {ref}")
    return manifest, documents


def ingest(client: TestClient, manifest: dict, documents: dict) -> tuple[dict, dict, dict]:
    ids, pages, measurements = {}, {}, {}
    for label, item in manifest["documentos"].items():
        start = perf_counter()
        file = (item["nombre"], documents[label], "application/pdf")
        receipt = client.post("/documents", files={"file": file}).raise_for_status().json()
        job = wait_for(client, f"/jobs/{receipt['trabajo_id']}", {"en_cola", "procesando"})
        measure = {"extraccion_ms": (perf_counter() - start) * 1000, "estado": job["estado"]}
        measurements[label] = measure
        if not item["indexable"]:
            if job["estado"] != "error":
                raise ValueError(f"Se esperaba rechazo de {label}: {job['estado']}")
            measure["motivo"] = job.get("error")
            continue
        if job["estado"] != "extraido":
            raise ValueError(f"No se pudo extraer {label}: {job}")
        doc = receipt["documento_id"]
        start = perf_counter()
        receipt = client.post(f"/documents/{doc}/index").raise_for_status().json()
        job = wait_for(client, f"/jobs/{receipt['trabajo_id']}", {"indice_en_cola", "indexando"})
        measure.update(indexacion_ms=(perf_counter() - start) * 1000, estado=job["estado"])
        if job["estado"] != "listo":
            raise ValueError(f"No se pudo indexar {label}: {job}")
        ids[label] = doc
        pages[doc] = (
            client.get(f"/documents/{doc}/representation").raise_for_status().json()["pages"]
        )
    return ids, pages, measurements


def locate(trace: dict, case: dict, ids: dict) -> list[dict]:
    result = []
    top = trace.get("top", [])
    sent = trace.get("contexto", {}).get("fuentes", [])
    for ref in case["referencias"]:
        positions = {
            i
            for i, hit in enumerate(top)
            if (hit["documento_id"], hit["pagina"]) == (ids[ref["doc"]], ref["page"])
        }
        candidates = [
            " ".join((hit.get("tabla") or {}).get("headers", [])) + " " + hit["texto_contexto"]
            for i, hit in enumerate(top)
            if i in positions
        ]
        passages = [
            s.get("encabezado", "") + " " + s["texto"]
            for s in sent
            if trace["enviados"][s["id"]] in positions
        ]
        result.append(
            ref
            | {
                "pagina_top_k": bool(positions),
                "anclas_top_k": covers(" ".join(candidates), ref["anchors"]),
                "anclas_enviadas": covers(" ".join(passages), ref["anchors"]),
            }
        )
    return result


def run(args: argparse.Namespace, manifest: dict, documents: dict) -> None:
    output = args.salida.resolve()
    if not output.is_relative_to(ROOT / "local"):
        raise ValueError("Guarda la evaluación en una carpeta nueva bajo local/.")
    with httpx.Client(base_url=diagnostic["acceptance"]["OLLAMA"], trust_env=False) as http:
        versions = http.get("/version").raise_for_status().json()
        tags = http.get("/tags").raise_for_status().json()["models"]
    models = {
        m["name"]: m["digest"] for m in tags if m["name"] in diagnostic["ollama"].EXPECTED_MODELS
    }
    if models.keys() != set(diagnostic["ollama"].EXPECTED_MODELS):
        raise ValueError("Faltan modelos locales.")
    output.mkdir(parents=True)
    write(output / "corpus.json", manifest)
    write(
        output / "configuracion.json",
        {
            "manifiesto_sha256": hashlib.sha256(args.corpus.read_bytes()).hexdigest(),
            "casos_ejecutados": [
                case["id"] for case in manifest["casos"] if not args.caso or case["id"] in args.caso
            ],
            "ollama": versions,
            "modelos": models,
            "pypdf": version("pypdf"),
            "codigo": {
                str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted((ROOT / "src").rglob("*.py"))
            },
        },
    )
    indexes = {}
    with ExitStack() as stack:
        for mode in ("bloques", "compactado"):
            app = create_app(output / mode, compact_pages=mode == "compactado")
            client = stack.enter_context(TestClient(app, base_url="http://127.0.0.1:8016/api/v1"))
            ids, pages, measurements = ingest(client, manifest, documents)
            write(output / mode / "fuentes.json", {"ids": ids, "ingesta": measurements})
            indexes[mode] = client, ids, pages
            print(mode, "ingesta terminada", flush=True)
        for i, case in enumerate(manifest["casos"]):
            if args.caso and case["id"] not in args.caso:
                continue
            modes = list(indexes)
            for mode in modes if i % 2 == 0 else modes[::-1]:
                client, ids, pages = indexes[mode]
                t = query(client, ids, pages, case["seleccion"], case["pregunta"], case["esperado"])
                t["referencias"] = locate(t, case, ids)
                write(output / mode / f"{case['id']}.json", t)
                job = t["trabajo"]
                print(mode, case["id"], (job.get("resultado") or job)["estado"], flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--salida", type=Path, required=True)
    parser.add_argument("--validar", action="store_true", help="Verifica el manifiesto sin Ollama.")
    parser.add_argument("--caso", action="append", help="Limita la ejecución a un ID. Repetible.")
    args = parser.parse_args()
    manifest, documents = verify(args.corpus)
    if set(args.caso or []) - {case["id"] for case in manifest["casos"]}:
        parser.error("Se indicó un caso que no figura en el manifiesto.")
    print(f"{len(documents)} PDF, {len(manifest['casos'])} casos verificados.", flush=True)
    if not args.validar:
        run(args, manifest, documents)


if __name__ == "__main__":
    main()
