"""Compare context formats while keeping the question and passages fixed."""

import argparse
import json
import re
import sys
from pathlib import Path
from time import perf_counter
from xml.etree.ElementTree import Element, SubElement, tostring

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from consulta_documental.consultas.answers import (  # noqa: E402
    MAX_PROMPT_BYTES,
    SYSTEM,
    ModelAnswer,
    build_context,
    validate_answer,
)
from consulta_documental.infraestructura import ollama  # noqa: E402

FORMATS = ("json", "texto", "markdown", "xml", "json_metadatos")


def source(document, page, text):
    return {
        "documento_id": document,
        "nombre": f"{document}.pdf",
        "revision_id": f"revision-{document}",
        "fragmento": 1,
        "bloque_id": f"bloque-{document}",
        "pagina": page,
        "inicio": 0,
        "texto": text,
    }


MAY = source("A", 3, "En mayo, cada turno diurno admite como máximo 18 solicitudes.")
MAY_OTHER = source("B", 7, "En mayo, cada turno diurno admite como máximo 24 solicitudes.")
JUNE = source("B", 4, "En junio, cada turno diurno admite como máximo 24 solicitudes.")
KEY = source("C", 2, "La clave de devolución para el área I+D <Centro> es RUBI-907.")
CASES = (
    (
        "directa",
        "¿Cuál es la clave de devolución del área I+D <Centro>?",
        [KEY],
        "respuesta",
        {"S1": "RUBI-907"},
    ),
    (
        "parafrasis",
        "¿Cuántas peticiones como mucho se reciben de día por turno en mayo?",
        [JUNE, MAY],
        "respuesta",
        {"S2": "18"},
    ),
    (
        "conflicto",
        "¿Cuál es el máximo de solicitudes por turno diurno en mayo según las fuentes?",
        [MAY, MAY_OTHER],
        "conflicto",
        {"S1": "18", "S2": "24"},
    ),
    (
        "abstencion",
        "¿Cuántas solicitudes se admiten por turno nocturno en mayo?",
        [MAY, JUNE],
        "insuficiente",
        {},
    ),
)


def serialize(kind, question, hits):
    baseline, sent = build_context(question, hits)
    if len(sent) != len(hits):
        raise ValueError(
            "Faltan pasajes en la línea base. Reduce el caso para todas las variantes."
        )
    if kind == "json":
        prompt = baseline
    elif kind == "texto":
        parts = [f"Pregunta\n{question}", "Fuentes"]
        parts.extend(f"{key}\n{hit['texto']}" for key, hit in sent.items())
        prompt = "\n\n".join(parts)
    elif kind == "markdown":
        parts = [f"# Pregunta\n{question}", "# Fuentes"]
        parts.extend(f"## {key}\n\n```text\n{hit['texto']}\n```" for key, hit in sent.items())
        prompt = "\n\n".join(parts)
    elif kind == "xml":
        root = Element("consulta")
        SubElement(root, "pregunta").text = question
        sources = SubElement(root, "fuentes")
        for key, hit in sent.items():
            node = SubElement(sources, "fuente", {"id": key})
            SubElement(node, "texto").text = hit["texto"]
        prompt = tostring(root, encoding="unicode")
    else:
        data = json.loads(baseline)
        for item in data["fuentes"]:
            hit = sent[item["id"]]
            item["documento"] = hit["documento_id"]
            item["pagina"] = hit["pagina"]
        prompt = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if len(SYSTEM.encode("utf-8")) + len(prompt.encode("utf-8")) > MAX_PROMPT_BYTES:
        raise ValueError(f"El formato {kind} excede el presupuesto común.")
    return prompt, sent


def includes(text, expected):
    return re.search(rf"(?<!\w){re.escape(expected)}(?!\w)", text, flags=re.IGNORECASE) is not None


def judge(answer, expected_state, expected_values, sent):
    correct_state = answer.estado == expected_state
    contains_values = all(includes(answer.respuesta, value) for value in expected_values.values())
    exactly_expected_sources = {cite.id for cite in answer.citas} == set(expected_values)
    correct_quotes = exactly_expected_sources and all(
        includes(cite.texto, expected_values[cite.id])
        and cite.pagina == sent[cite.id]["pagina"]
        and sent[cite.id]["texto"][cite.inicio : cite.fin] == cite.texto
        for cite in answer.citas
    )
    return {
        "estado_correcto": correct_state,
        "valores_presentes": contains_values,
        "citas_correctas": correct_quotes,
        "valida": correct_state and contains_values and correct_quotes,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", type=Path, required=True)
    parser.add_argument("--ollama", action="store_true", help="Ejecuta la generación con qwen3:8b.")
    args = parser.parse_args()
    if args.ollama:
        diagnosis = ollama.diagnose()
        if diagnosis["estado"] != "disponible":
            parser.error(diagnosis["mensaje"])

    rows = []
    for offset, (name, question, hits, expected_state, expected_values) in enumerate(CASES):
        for kind in FORMATS[offset:] + FORMATS[:offset]:
            prompt, sent = serialize(kind, question, hits)
            row = {
                "caso": name,
                "formato": kind,
                "bytes_usuario": len(prompt.encode("utf-8")),
            }
            if args.ollama:
                usage = {}
                start = perf_counter()
                try:
                    raw = ollama.chat(SYSTEM, prompt, ModelAnswer.model_json_schema(), usage=usage)
                    answer = validate_answer(raw, sent)
                    row.update(judge(answer, expected_state, expected_values, sent))
                    row["resultado"] = answer.model_dump()
                except ollama.GenerationError as exc:
                    row.update(valida=False, error=str(exc))
                row["ms"] = round((perf_counter() - start) * 1000, 3)
                row["contadores"] = usage
            rows.append(row)
            print(
                f"{name} | {kind} | {row['bytes_usuario']} bytes | "
                f"{row.get('valida', 'sin inferencia')}",
                flush=True,
            )

    summary = {}
    for kind in FORMATS:
        group = [row for row in rows if row["formato"] == kind]
        summary[kind] = {"bytes_totales_usuario": sum(row["bytes_usuario"] for row in group)}
        if args.ollama:
            summary[kind].update(pasaron=sum(row["valida"] for row in group), casos=len(group))
    report = {
        "modelo": ollama.GENERATION_MODEL if args.ollama else None,
        "contexto_modelo": ollama.GENERATION_CONTEXT if args.ollama else None,
        "resumen": summary,
        "corridas": rows,
    }
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    with args.salida.open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
