"""Audita una ejecución guardada sin cargar Ollama ni crear nuevos resultados."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median

import pypdf

from ensayo import valid_citations
from fixtures import PAGES

ROOT = Path(__file__).resolve().parent
GIB = 2**30


def percentile95(samples):
    return sorted(samples)[math.ceil(0.95 * len(samples)) - 1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    data = json.loads((args.directory / "resultados.json").read_text(encoding="utf-8"))
    measured = [json.loads(line) for line in (args.directory / "memoria.jsonl")
                .read_text(encoding="utf-8-sig").splitlines()]
    case_file = ROOT / "casos.json"
    assert data["cases_sha256"] == hashlib.sha256(case_file.read_bytes()).hexdigest()
    cases = {case["id"]: case for case in json.loads(case_file.read_text(encoding="utf-8"))}
    for doc, ref_pages in PAGES.items():
        path = ROOT / "pdf" / f"circular-{doc}.pdf"
        assert data["documents"][doc]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        reader = pypdf.PdfReader(path)
        for number, ((title, lines), page) in enumerate(zip(ref_pages, reader.pages, strict=True), 1):
            text = page.extract_text().strip()
            assert text == data["passages"][f"{doc}-{number}"]
            assert all(line in text for line in [title, *lines, f"Folio {number+40}"])

    controls = [{"id": "A-1", "text": data["passages"]["A-1"]}]
    for cite in [{"id": "X-99", "texto": "Registro de solicitudes"},
                 {"id": "B-3", "texto": "La clave de devolución es ZAFIRO-482."},
                 {"id": "A-1", "texto": "La recepción es en la mesa Magnolia."}]:
        assert not valid_citations({"estado": "respuesta", "citas": [cite]}, controls)

    groups = {"todos": [], "ya residentes al inicio de la consulta": []}
    previous_models = data["after_index_models"]
    retrieved = relevant = abstained = negative = valid = passed = 0
    for run in data["runs"]:
        case = cases[run["case"]]
        hits = [{"id": key, "text": data["passages"][key]} for key in run["sent"]]
        assert all(h["id"].split("-")[0] in case["seleccion"] for h in run["ranked"])
        assert run["sent"] == [h["id"] for h in run["ranked"][:data["top_k"]]]
        expected = set(case["paginas"])
        relevant += len(expected)
        retrieved += len(expected.intersection(run["sent"]))
        answer = run["answer"]
        if case["estado"] == "insuficiente":
            negative += 1
        if "invalid_output" not in answer:
            assert valid_citations(answer, hits) == run["valid_citations"]
            if case["estado"] == "insuficiente":
                abstained += int(answer["estado"] == "insuficiente" and not answer["citas"])
            if run["valid_citations"]:
                valid += len(answer["citas"])
            if run["passed"]:
                assert answer["estado"] == case["estado"]
                assert {c["id"] for c in answer["citas"]} == expected
                evidence = " ".join(c["texto"] for c in answer["citas"]).casefold()
                assert all(term.casefold() in evidence for term in case["terminos"])
        passed += int(run["passed"])
        groups["todos"].append(run)
        if {data["embedding_model"], data["model"]} <= {m["name"] for m in previous_models}:
            groups["ya residentes al inicio de la consulta"].append(run)
        previous_models = run["resident_after"]
    print("Extracción verificada, 6 páginas. Tres controles de citas rechazados.")
    print(f"Pasajes esperados en top-2 {retrieved}/{relevant}, abstenciones {abstained}/{negative}, "
          f"citas literales válidas {valid}, casos correctos {passed}/{len(data['runs'])}.")
    for label, runs in groups.items():
        if not runs:
            continue
        print(label, "n =", len(runs))
        for stage in runs[0]["times_ms"]:
            values = [r["times_ms"][stage] for r in runs]
            print(stage, "mediana/p95 ms", round(median(values), 3), round(percentile95(values), 3))
    assert measured and measured[0]["unix_s"] <= data["start_unix_s"]
    print("Muestras de memoria:", len(measured), "intervalo máximo (s):",
          round(max(b["unix_s"] - a["unix_s"] for a,b in zip(measured, measured[1:])), 3))
    for label, series in {
        "RAM usada sistema": [s["total_ram"] - s["available_ram"] for s in measured],
        "Working set Ollama": [s["ollama_ws"] for s in measured],
        "Working set Python": [s["python_ws"] for s in measured],
        "VRAM dedicada (adaptadores)": [sum(g["DedicatedUsage"] for g in s["gpu"]) for s in measured],
        "RAM compartida GPU (adaptadores)": [sum(g["SharedUsage"] for g in s["gpu"]) for s in measured],
    }.items():
        print(label, "inicial/pico GiB", round(series[0]/GIB, 3), round(max(series)/GIB, 3))


if __name__ == "__main__":
    main()
