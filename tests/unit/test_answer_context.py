import json

import pytest

from consulta_documental.consultas.answers import (
    SYSTEM,
    answer_schema,
    build_context,
    include_relative_antecedent,
    validate_answer,
)
from consulta_documental.consultas.conditions import supports_requested_cause
from consulta_documental.infraestructura.ollama import GenerationError


def test_requires_a_citation_about_the_requested_cause():
    question = "¿Cómo pueden verificar una compra por correo y por qué podrían aplazarla?"
    assert not supports_requested_cause(question, ["El pago se valida por correo electrónico."])
    assert supports_requested_cause(
        question, ["La compra del cliente puede ser aplazada para la comprobación antifraude."]
    )


def test_relative_quote_preserves_the_antecedent_within_the_same_passage():
    context = (
        "Hay un informe previo. El comité mantiene el archivo, "
        "donde se guardan los originales. Se revisa cada mes."
    )
    excerpt = "donde se guardan los originales."
    text, start = include_relative_antecedent(context, excerpt, context.index(excerpt))
    assert text == "El comité mantiene el archivo, donde se guardan los originales."
    assert context[start : start + len(text)] == text


def test_context_limit_excludes_a_passage_and_rejects_a_citation_to_it(monkeypatch):
    """CA-08. El validador usa el inventario que entró efectivamente en el contexto."""
    monkeypatch.setattr(
        "consulta_documental.consultas.answers.MAX_PROMPT_BYTES", len(SYSTEM.encode("utf-8")) + 100
    )
    hits = [{"texto": "Pasaje válido."}, {"texto": "á" * 100}]
    prompt, sent = build_context("¿Qué dice?", hits)
    assert json.loads(prompt)["fuentes"] == [{"id": "S1", "texto": "Pasaje válido."}]
    raw = json.dumps(
        {
            "estado": "respuesta",
            "respuesta": "Texto.",
            "citas": [
                {"id": "S2", "texto": "áá"},
            ],
        }
    )
    with pytest.raises(GenerationError):
        validate_answer(raw, sent)


def test_short_statement_choices_do_not_allow_rewriting_or_switching_sources():
    texts = ["El maximo es 3.", "El maximo es 4."]
    hits = [{"texto": text, "texto_contexto": text} for text in texts]
    _, sent = build_context("¿Cuál es el máximo?", hits)
    fields = answer_schema(sent)["$defs"]["ModelCitation"]["properties"]
    assert fields["texto"]["enum"] == texts
    for invalid in ("El máximo es 3.", texts[1]):
        raw = json.dumps(
            {"estado": "respuesta", "respuesta": "3", "citas": [{"id": "S1", "texto": invalid}]}
        )
        with pytest.raises(GenerationError, match="no coincide"):
            validate_answer(raw, sent)


def test_repeated_quote_alone_does_not_establish_a_conflict():
    text = "Se aceptan 18 solicitudes."
    hits = [
        {
            "texto": text,
            "inicio": 0,
            "bloque_id": key,
            "documento_id": key,
            "revision_id": key,
            "nombre": key,
            "pagina": 1,
            "fragmento": 1,
        }
        for key in ("a", "b")
    ]
    _, sent = build_context("¿Cuántas solicitudes se aceptan?", hits)
    raw = json.dumps(
        {
            "estado": "conflicto",
            "respuesta": "Valores distintos.",
            "citas": [{"id": key, "texto": text} for key in sent],
        }
    )
    with pytest.raises(GenerationError, match="mismo texto"):
        validate_answer(raw, sent)
