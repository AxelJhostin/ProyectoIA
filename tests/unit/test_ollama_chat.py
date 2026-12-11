import io
import json
from urllib.error import HTTPError

import pytest

from consulta_documental.infraestructura import ollama

REPETITION = b'{"error":"prediction aborted, token repeat limit reached"}'


def mock_chat(monkeypatch, replies):
    payloads = []
    responses = iter(replies)

    def open_request(request, timeout):
        payloads.append(json.loads(request.data))
        body = next(responses)
        if isinstance(body, bytes):
            raise HTTPError(request.full_url, 500, "Server error", {}, io.BytesIO(body))
        return io.BytesIO(json.dumps(body).encode("utf-8"))

    monkeypatch.setattr(ollama.OPENER, "open", open_request)
    return payloads


def test_token_repetition_retries_with_penalty_and_identical_evidence(monkeypatch):
    recovered = {
        "model": "qwen3:8b",
        "done": True,
        "done_reason": "stop",
        "message": {"content": "respuesta estructurada"},
    }
    payloads = mock_chat(monkeypatch, [REPETITION, recovered])

    assert ollama.chat("reglas", "pasaje literal", {"type": "object"}) == "respuesta estructurada"
    first, second = payloads
    assert second["options"].pop("repeat_penalty") == 1.10
    assert first == second


def test_retry_stops_after_two_attempts(monkeypatch):
    payloads = mock_chat(monkeypatch, [REPETITION, REPETITION])

    with pytest.raises(ollama.GenerationError, match="repetición incluso tras reintentar"):
        ollama.chat("reglas", "pasaje", {})
    assert len(payloads) == 2


def test_generic_http_error_keeps_status_without_exposing_server_body(monkeypatch):
    payloads = mock_chat(monkeypatch, [b'{"error":"mensaje interno"}'])

    with pytest.raises(ollama.GenerationError) as error:
        ollama.chat("reglas", "pasaje", {})
    assert "HTTP 500" in str(error.value)
    assert "mensaje interno" not in str(error.value)
    assert len(payloads) == 1
