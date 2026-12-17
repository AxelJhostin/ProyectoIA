from dataclasses import asdict

import pytest

from consulta_documental.consultas.answers import aggregate_rows, answer_from_rows, table_columns
from consulta_documental.consultas.conditions import compatible
from consulta_documental.documentos.extraction import page_blocks
from consulta_documental.documentos.segmentation import index_fragments
from consulta_documental.documentos.tables import locate_rows, mentions_row, requested_columns
from consulta_documental.infraestructura.ollama import GenerationError

HEADER = "Estación     Reparto 1 /     Media (s)      Total\n             2"
ROWS = (
    "Costa        2 / 3           4,11           5\nSierra       7 / 1           3,92           8"
)


def test_wrapped_headers_and_values_are_anchored_to_canonical_reading_order():
    layout = HEADER + "\n" + ROWS
    original = "\n \n".join("Estación Reparto 1 / 2 Media (s) Total".split() + ROWS.split())
    rows = locate_rows(layout, original)
    assert len(rows) == 2
    assert rows[1].headers == ["Estación", "Reparto 1 / 2", "Media (s)", "Total"]
    assert rows[1].values == ["Sierra", "7 / 1", "3,92", "8"]
    compact = " ".join(original.split())
    assert compact[rows[1].start :] == "Sierra 7 / 1 3,92 8"
    assert not locate_rows(layout, original.replace("3,92", "3,21"))
    assert not locate_rows(layout, original + "\n" + original)
    assert not mentions_row("Sierra Nevada", "Sier")


@pytest.mark.parametrize("compact", [True, False])
def test_unknown_headers_do_not_assign_units_or_generate_citations(compact):
    rows = locate_rows(ROWS, ROWS)
    assert len(rows) == 2 and all(not row.headers for row in rows)
    page = asdict(page_blocks(ROWS, "rev", 1))
    page["rows"] = [asdict(row) for row in rows]
    fragments = index_fragments([page], compact)
    assert fragments[-1].text.startswith("Sierra\n")
    result = answer_from_rows(
        '{"columnas":["Media (s)"]}', {"S1": {"tabla": page["rows"][1]}}, "Media para Sierra"
    )
    assert result.estado == "insuficiente" and result.citas == []


def test_invalid_column_schema_is_a_generation_error():
    with pytest.raises(GenerationError):
        answer_from_rows('{"columnas":["Media"],"valor":"9999"}', {}, "Media para Sierra")


@pytest.mark.parametrize(
    ("question", "raw"),
    [
        ("¿Cuál fue la media en ms de Sierra?", '{"columnas":["Req/s"]}'),
        (
            "¿Qué tasa de solicitudes por segundo y qué media en ms obtuvo Sierra?",
            '{"columnas":["Media (ms)"]}',
        ),
        ("¿Cuál fue la media en ms de Sierra?", '{"columnas":["Media (ms)","Req/s"]}'),
    ],
)
def test_rejects_existing_but_unrequested_columns_and_missing_metrics(question, raw):
    table = {"headers": ["Método", "Media (ms)", "Req/s"], "values": ["Sierra", "4", "25"]}
    with pytest.raises(GenerationError, match="no coincide"):
        answer_from_rows(raw, {"S1": {"tabla": table}}, question)


def test_matches_named_metric_in_the_question_and_respects_unit():
    row = {"headers": ["Método", "Media (ms)", "Req/s"], "values": ["Sierra", "4", "25"]}
    assert requested_columns("¿Cuál es la media en milisegundos de Sierra?", row) == {"Media (ms)"}
    assert not requested_columns("¿Cuál es la media en segundos de Sierra?", row)
    assert not requested_columns("¿Cuál es la mediana (ms) de Sierra?", row)
    assert not requested_columns("¿Qué media y qué mediana obtuvo Sierra?", row)
    question = "¿Cuál es la media de Sierra? Cita la fila con su Req/s."
    assert requested_columns(question, row) == {"Media (ms)"}


def test_matches_exact_day_year_and_explicit_shift():
    assert compatible(
        "turno diurno del 3 de mayo de 2025", "En el turno de día del 3 de mayo de 2025"
    )
    assert not compatible("3 de mayo de 2025", "Registro del 3 de mayo de 2024")
    assert not compatible("3 de mayo de 2025", "Registro sin fecha")
    assert not compatible("3 de mayo", "Registro del 13 de mayo de 2025")
    assert not compatible("turno diurno de mayo", "En mayo, el turno nocturno")


def test_routes_table_metrics_to_each_named_entity_and_period():
    layout = "Registro de febrero\n" + HEADER + "\n" + ROWS
    original = "Registro de febrero Estación Reparto 1 / 2 Media (s) Total " + " ".join(
        ROWS.split()
    )
    rows = locate_rows(layout, original)
    assert all(row.title == "Registro de febrero" and row.group_size == 2 for row in rows)
    hits = {"S1": {"tabla": asdict(rows[0])}, "S2": {"tabla": asdict(rows[1])}}
    question = "¿Qué media obtuvo Costa en febrero y qué total obtuvo Sierra en febrero?"
    assert table_columns(hits, question) == {"S1": {"Media (s)"}, "S2": {"Total"}}
    hits["S3"] = {"tabla": asdict(rows[0]) | {"title": "Registro de marzo"}}
    assert table_columns(hits, "¿Qué media obtuvo Costa en febrero y qué total obtuvo Sierra?") == {
        "S1": {"Media (s)"},
        "S2": {"Total"},
    }


def test_aggregate_uses_named_rows_for_sum_and_requires_whole_table_for_extreme():
    rows = {}
    for key, name, value in [("S1", "Costa", "0,1"), ("S2", "Sierra", "0,2")]:
        rows[key] = {
            "documento_id": "D",
            "pagina": 1,
            "tabla": {
                "headers": ["Región", "Riego (L)"],
                "values": [name, value],
                "header_start": 0,
                "group_size": 2,
            },
        }
    plan = {key: {"Riego (L)"} for key in rows}
    assert aggregate_rows("suma", rows, plan, "Riego de Costa y Sierra en total") == (
        "Riego (L) en total: 0,3 (S1, S2)."
    )
    assert aggregate_rows("máximo", rows, plan, "Mayor riego") == (
        "Riego (L), máximo: Sierra, 0,2 (S1, S2)."
    )
    assert aggregate_rows("máximo", rows, {"S2": {"Riego (L)"}}, "Mayor riego") is None
