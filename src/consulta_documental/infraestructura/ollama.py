"""Loopback transport for Ollama diagnosis, embeddings and generation."""

import json
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from consulta_documental.consultas.vectors import EmbeddingProfile, normalize

EMBEDDING_MODEL = "qwen3-embedding:0.6b"
GENERATION_MODEL = "qwen3:8b"
EXPECTED_MODELS = (GENERATION_MODEL, EMBEDDING_MODEL)
GENERATION_CONTEXT = 4096
GENERATION_LIMIT = 384
REPEAT_PENALTY_ON_RETRY = 1.10
BASE_URL = "http://127.0.0.1:11434"
QUERY_PREFIX = (
    "Instruct: Retrieve passages that answer the question from the selected documents.\nQuery: "
)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = build_opener(ProxyHandler({}), NoRedirect())


class EmbeddingUnavailable(RuntimeError):
    pass


class GenerationError(RuntimeError):
    pass


class IncompleteGeneration(GenerationError):
    pass


def chat(system: str, prompt: str, schema: dict, *, usage: dict[str, int] | None = None) -> str:
    payload = {
        "model": GENERATION_MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        "format": schema,
        "stream": False,
        "think": False,
        "keep_alive": "5m",
        "options": {
            "num_ctx": GENERATION_CONTEXT,
            "num_predict": GENERATION_LIMIT,
            "temperature": 0,
            "seed": 42,
        },
    }
    if usage is not None:
        usage["intentos_generacion"] = 1
    try:
        result = request_chat(payload)
    except RepeatedTokens:
        payload["options"]["repeat_penalty"] = REPEAT_PENALTY_ON_RETRY
        if usage is not None:
            usage["intentos_generacion"] = 2
        try:
            result = request_chat(payload)
        except RepeatedTokens as exc:
            raise IncompleteGeneration(
                "Ollama detuvo la generación por repetición incluso tras reintentar. "
                "Prueba a reformular la pregunta."
            ) from exc
    if not isinstance(result, dict) or result.get("model") != GENERATION_MODEL:
        raise GenerationError("Ollama devolvió una respuesta de un modelo distinto del solicitado.")
    copy_counters(
        result,
        usage,
        {
            "prompt_eval_count": "tokens_entrada_generacion",
            "eval_count": "tokens_salida_generacion",
            "load_duration": "carga_generacion_ns",
        },
    )
    if result.get("done") is not True or result.get("done_reason") != "stop":
        raise IncompleteGeneration("El modelo no completó la respuesta.")
    message = result.get("message")
    if not isinstance(message, dict) or not isinstance(message.get("content"), str):
        raise GenerationError("Ollama devolvió una respuesta sin contenido válido.")
    return message["content"]


class RepeatedTokens(GenerationError):
    pass


def request_chat(payload: dict) -> object:
    request = Request(
        f"{BASE_URL}/api/chat",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with OPENER.open(request, timeout=240) as response:
            return json.load(response)
    except HTTPError as exc:
        with exc:
            if exc.code == 500 and b"token repeat limit reached" in exc.read(4096).lower():
                raise RepeatedTokens(
                    "Ollama detuvo la generación por repetición de tokens."
                ) from exc
        if exc.code == 404:
            raise GenerationError(
                f"Comprueba que {GENERATION_MODEL} esté disponible en Ollama."
            ) from exc
        raise GenerationError(f"Ollama no pudo generar la respuesta (HTTP {exc.code}).") from exc
    except OSError as exc:
        raise GenerationError("Falló la conexión con Ollama durante la generación.") from exc
    except ValueError as exc:
        raise GenerationError("Ollama devolvió una respuesta que no se pudo leer.") from exc


def embedding_profile() -> EmbeddingProfile:
    try:
        with OPENER.open(f"{BASE_URL}/api/tags", timeout=2) as response:
            models = json.load(response)["models"]
        digest = next((model["digest"] for model in models if model["name"] == EMBEDDING_MODEL), "")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise EmbeddingUnavailable(
            "No se pudo comprobar el modelo de embeddings en Ollama."
        ) from exc
    if not isinstance(digest, str) or not digest.strip():
        raise EmbeddingUnavailable(f"El modelo local {EMBEDDING_MODEL} no está disponible.")
    return EmbeddingProfile(EMBEDDING_MODEL, digest)


def embed(
    texts: list[str],
    profile: EmbeddingProfile,
    *,
    usage: dict[str, int] | None = None,
) -> list[tuple[float, ...]]:
    payload = {
        "model": profile.model,
        "input": texts,
        "truncate": False,
        "keep_alive": "5m",
        "options": {"num_ctx": 4096},
    }
    request = Request(
        f"{BASE_URL}/api/embed",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with OPENER.open(request, timeout=120) as response:
            data = json.load(response)
    except OSError as exc:
        raise EmbeddingUnavailable("Falló la generación de embeddings en Ollama local.") from exc
    if not isinstance(data, dict) or data.get("model") != profile.model:
        raise ValueError("Ollama devolvió un modelo de embeddings distinto del solicitado.")
    raw = data.get("embeddings")
    if not isinstance(raw, list) or len(raw) != len(texts):
        raise ValueError("Ollama devolvió un lote de embeddings incompleto.")
    copy_counters(
        data,
        usage,
        {"prompt_eval_count": "tokens_embedding", "load_duration": "carga_embedding_ns"},
    )
    return [normalize(vector) for vector in raw]


def copy_counters(data: dict, usage: dict[str, int] | None, fields: dict[str, str]) -> None:
    if usage is not None:
        for field, name in fields.items():
            value = data.get(field)
            if type(value) is int and value >= 0:
                usage[name] = value


def diagnose() -> dict:
    try:
        with OPENER.open("http://127.0.0.1:11434/api/tags", timeout=2) as response:
            inventory = json.load(response)
            names = {model["name"] for model in inventory["models"]}
    except (OSError, ValueError, KeyError, TypeError):
        return {
            "estado": "no_disponible",
            "mensaje": "Abre Ollama y vuelve a comprobar la conexión.",
        }
    missing = [model for model in EXPECTED_MODELS if model not in names]
    if missing:
        return {
            "estado": "faltan_modelos",
            "modelos_faltantes": missing,
            "mensaje": "Comprueba que los modelos requeridos aparecen en ollama list.",
        }
    return {"estado": "disponible", "mensaje": "Ollama y los modelos requeridos están disponibles."}
