import io
import json
from urllib.error import URLError

from consulta_documental.infraestructura import ollama


def test_diagnosis_reports_missing_model_then_available(monkeypatch):
    names = ["qwen3:8b"]

    def open_inventory(url, timeout):
        assert url == "http://127.0.0.1:11434/api/tags"
        assert timeout == 2
        return io.BytesIO(json.dumps({"models": [{"name": name} for name in names]}).encode())

    monkeypatch.setattr(ollama.OPENER, "open", open_inventory)
    assert ollama.diagnose()["modelos_faltantes"] == ["qwen3-embedding:0.6b"]
    names.append("qwen3-embedding:0.6b")
    assert ollama.diagnose()["estado"] == "disponible"


def test_diagnosis_reports_unavailable_without_loading_models(monkeypatch):
    def disconnected(url, timeout):
        raise URLError("connection refused")

    monkeypatch.setattr(ollama.OPENER, "open", disconnected)
    result = ollama.diagnose()
    assert result["estado"] == "no_disponible"
    assert "Abre Ollama" in result["mensaje"]
