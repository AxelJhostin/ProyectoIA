"""Check the stage 1 controls and subsequent probes without running Ollama."""

import argparse
import json
from collections import Counter
from pathlib import Path

CONTROLS = {"ambas", "media", "A", "B", "AB", "parafrasis", "conflicto"}
TABLES = {
    "ambas": ("T", 3, "Least Connections", "Req/s: 5259,01", "Media (ms): 0,951"),
    "media": ("T", 3, "Least Connections", "Media (ms): 0,951"),
    "otra-fila": ("T", 3, "Round Robin", "Media (ms): 1,013"),
    "reordenada": ("R", 1, "Cobalto", "Media (ms): 2,15"),
    "reservada": ("V", 1, "Mirador", "Caudal (L/s): 16,3"),
}


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def supported(name: str, answer: dict, ids: dict) -> bool:
    text = answer["respuesta"]
    citations = answer["citas"]

    def cited(label: str, page: int, *terms: str) -> bool:
        return any(
            c["documento_id"] == ids[label]
            and c["pagina"] == page
            and all(term in c["texto"] for term in terms)
            for c in citations
        )

    if answer["estado"] == "insuficiente":
        return not citations and "ZAFIRO" not in text
    case = name.split("-neutral-")[0]
    if case in TABLES:
        label, page, entity, *fields = TABLES[case]
        required = [part for field in fields for part in field.split(": ")]
        return (
            entity in text
            and all(field in text for field in fields)
            and (case != "media" or "5259,01" not in text)
            and len(citations) == 1
            and cited(label, page, entity, *required)
        )
    if name in CONTROLS:
        if "ZAFIRO-482" not in text or not cited("B", 3, "ZAFIRO-482"):
            return False
        if name == "conflicto":
            return "RUBINO-719" in text and cited("C", 3, "RUBINO-719")
        return len(citations) == 1
    if "18" not in text:
        return False
    if name.startswith("coincidencia-"):
        return "24" not in text and (cited("D", 1, "18") or cited("E", 1, "18"))
    if not cited("D", 1, "18"):
        return False
    if name.startswith("desacuerdo-"):
        return "24" in text and cited("F", 1, "24")
    if name.startswith("ambos-periodos-"):
        return "24" in text and cited("G", 1, "24")
    return "24" not in text or ("nocturn" in text.lower() and cited("I", 1, "24"))


def review(name: str, trace: dict, ids: dict) -> str:
    answer = trace["trabajo"].get("resultado")
    if not answer:
        return "error_tecnico"
    state = answer["estado"]
    missing = name in {"A", "sin-encabezado"} or name.startswith("ausente-")
    conflict = name == "conflicto" or name.startswith("desacuerdo-")
    if (state == "conflicto") != conflict:
        return "conflicto_omitido" if conflict else "falso_conflicto"
    if (state == "insuficiente") != missing:
        return "respuesta_sin_evidencia" if missing else "abstencion_indebida"
    selection = {ids[k] for k in trace["seleccion"]}
    if any(hit["documento_id"] not in selection for hit in trace["top"]):
        return "seleccion"
    if not all(trace["rangos_verificados"] + trace.get("originales_verificados", [])):
        return "rangos"
    sources = {s["id"]: s for s in trace["contexto"]["fuentes"]}
    for citation in answer["citas"]:
        key = citation["id"]
        if key not in sources:
            return "cita_ajena"
        hit = trace["top"][trace["enviados"][key]]
        if any(
            hit[k] != citation[k] for k in ("documento_id", "revision_id", "pagina", "fragmento")
        ):
            return "procedencia"
        evidence = sources[key].get("encabezado", "") + " " + sources[key]["texto"]
        if " ".join(citation["texto"].split()) not in " ".join(evidence.split()):
            return "literalidad"
    return "correcta" if supported(name, answer, ids) else "valor_o_respaldo"


def summarize(folder: Path) -> dict:
    results = {}
    for mode in ("bloques", "compactado"):
        directory = folder / mode
        ids = read(directory / "fuentes.json")["ids"]
        for path in sorted(directory.glob("*.json")):
            if path.stem != "fuentes":
                results[f"{mode}/{path.stem}"] = review(path.stem, read(path), ids)
        if any(f"{mode}/{name}" not in results for name in CONTROLS):
            raise ValueError(f"Faltan controles de {mode}.")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, type=Path)
    parser.add_argument("--actual", required=True, type=Path)
    args = parser.parse_args()
    base, actual = summarize(args.base), summarize(args.actual)
    controls = {k for k in base if k.split("/")[1] in CONTROLS}
    print("Base", dict(Counter(base[k] for k in controls)))
    print("Mismas preguntas", dict(Counter(actual[k] for k in controls)))
    print("Casos adicionales", dict(Counter(v for k, v in actual.items() if k not in controls)))
    for case, status in actual.items():
        if status != "correcta":
            print(case, status)
    if len(actual) != 52 or set(actual.values()) != {"correcta"}:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
