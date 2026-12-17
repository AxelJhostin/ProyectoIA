import runpy
from pathlib import Path

import pytest

supported = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "scripts/revisar-diagnostico.py")
)["supported"]

IDS = {"D": "doc-mayo", "G": "doc-junio"}


def test_does_not_approve_swapped_values_in_a_real_conflict():
    citations = [
        {
            "id": "S1",
            "documento_id": "F",
            "pagina": 1,
            "texto": "En mayo, cada turno diurno admite como maximo 24 solicitudes.",
        },
        {
            "id": "S2",
            "documento_id": "D",
            "pagina": 1,
            "texto": "En mayo, cada turno diurno admite como maximo 18 solicitudes.",
        },
    ]
    text = " ".join(f"{cite['id']}: {cite['texto']}" for cite in citations)
    answer = {"estado": "conflicto", "respuesta": text, "citas": citations}
    ids = {"D": "D", "F": "F"}
    assert supported("desacuerdo-directa-0", answer, ids) is True
    answer["respuesta"] = text.replace("18", "XX").replace("24", "18").replace("XX", "24")
    assert supported("desacuerdo-directa-0", answer, ids) is None


@pytest.mark.parametrize(
    ("text", "page", "verdict"),
    [
        (
            "En junio el máximo diurno es 24 solicitudes (S2). En mayo es 18 solicitudes por turno diurno (S1).",
            1,
            True,
        ),
        (
            "En junio el máximo diurno es 18 solicitudes (S2). En mayo es 24 solicitudes por turno diurno (S1).",
            1,
            None,
        ),
        (
            "En mayo el máximo diurno es 24 solicitudes (S2). En junio es 18 solicitudes por turno diurno (S1).",
            1,
            None,
        ),
        (
            "En junio el máximo diurno es 24 minutos (S2). En mayo es 18 solicitudes por turno diurno (S1).",
            1,
            None,
        ),
        (
            "En junio el máximo diurno es 24 solicitudes (S1). En mayo es 18 solicitudes por turno diurno (S2).",
            1,
            None,
        ),
        (
            "En junio el máximo diurno es 24 solicitudes (S2). En mayo es 18 solicitudes por turno diurno (S1).",
            2,
            False,
        ),
    ],
)
def test_checks_each_claim_with_its_own_attribution(text, page, verdict):
    answer = {
        "estado": "respuesta",
        "respuesta": text,
        "citas": [
            {
                "id": "S1",
                "documento_id": IDS["D"],
                "pagina": page,
                "texto": "En mayo se permiten 18 solicitudes por turno diurno.",
            },
            {
                "id": "S2",
                "documento_id": IDS["G"],
                "pagina": 1,
                "texto": "En junio se permiten 24 solicitudes por turno diurno.",
            },
        ],
    }
    assert supported("ambos-periodos-0", answer, IDS) is verdict
