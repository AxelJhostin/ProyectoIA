"""Audita los pares y resume los dictámenes semánticos sin volver a invocar al modelo."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("resultados", type=Path)
    args = parser.parse_args()
    spec = HERE / "casos_nuevos.json"
    meta = json.loads((args.resultados / "entorno.json").read_text(encoding="utf-8"))
    if hashlib.sha256(spec.read_bytes()).hexdigest() != meta["cases_hash"]:
        raise ValueError("Cambió el conjunto de preguntas")
    cases = {c["id"]: c for c in json.loads(spec.read_text(encoding="utf-8"))["casos"]}
    scores = defaultdict(Counter)
    costs = defaultdict(list)
    pairs = {}
    log = args.resultados / "ejecuciones.jsonl"
    with (args.resultados / "revision.csv").open(encoding="utf-8", newline="") as f:
        review = list(csv.DictReader(f))
    marks = {(r["caso"], int(r["ronda"]), mode): int(r[mode]) for r in review
             for mode in ("base", "ajuste")}
    expected = {(c, r, m) for c in cases for r in (1, 2) for m in ("base", "ajuste")}
    if set(marks) != expected or len(review) * 2 != len(expected):
        raise ValueError("Revisión incompleta o duplicada")
    for line in log.read_text(encoding="utf-8").splitlines():
        run = json.loads(line)
        key = (run["caso"], run["ronda"], run["modo"])
        if key in pairs:
            raise ValueError(f"Registro duplicado: {key}")
        case = cases[run["caso"]]
        if run["contexto"] != case["contexto"]:
            raise ValueError(f"Cambio de contexto: {key}")
        mark = marks[key]
        if mark not in (0, 1):
            raise ValueError(f"Dictamen desconocido: {key}")
        if mark:
            answer = run["respuesta"]
            cites = answer["citas"]
            if not run["citas_validas"] or answer["estado"] != case["estado"]:
                raise ValueError(f"Estado o cita incorrectos: {key}")
            if not set(case["apoyo"]) <= {c["id"] for c in cites}:
                raise ValueError(f"Falta evidencia de una fuente: {key}")
            for c in cites:
                if (c["id"] not in case["contexto"] or not c["texto"].strip()
                        or c["texto"] not in meta["pasajes"][c["id"]]):
                    raise ValueError(f"Cita sin correspondencia literal: {key}")
        pairs[key] = mark
        scores[case["grupo"]][run["modo"]] += mark
        costs[run["modo"]].append((run["ms"], len(run["llamadas"]),
                                  sum(c["metrics"].get("eval_count", 0) for c in run["llamadas"])))
    if set(pairs) != expected:
        raise ValueError("Faltan pares en el registro")
    print("Resultados por grupo (base, ajuste), con las dos rondas:")
    for group, count in scores.items():
        print(group, count["base"], count["ajuste"])
    paired = Counter((pairs[c, r, "base"], pairs[c, r, "ajuste"]) for c in cases for r in (1, 2))
    print("Matriz pareada", dict(sorted(paired.items())))
    for mode, values in costs.items():
        ms, calls, tokens = zip(*values)
        stable = [c for c in cases if all(pairs[c, r, mode] for r in (1, 2))]
        print(mode, "mediana ms", round(median(ms), 1), "llamadas", sum(calls),
              "tokens de salida", sum(tokens), "preguntas correctas en ambas rondas", stable)


if __name__ == "__main__":
    main()
