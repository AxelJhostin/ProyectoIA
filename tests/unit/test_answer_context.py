import json

import pytest

from consulta_documental.consultas.answers import SYSTEM, build_context, validate_answer
from consulta_documental.infraestructura.ollama import GenerationError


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
