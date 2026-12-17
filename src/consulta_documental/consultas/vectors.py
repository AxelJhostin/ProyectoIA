"""Validation, float32 encoding and exact cosine scoring."""

import math
import struct
from dataclasses import dataclass

DIMENSIONS = 1024
LEGACY_PIPELINE = "bloque-pagina-v1-qwen-instruct-ctx4096"
PIPELINE = "pagina-compactada-v2-qwen-instruct-ctx4096"
BLOCK_PROSE_PIPELINE = "bloques-prosa-v3-qwen-instruct-ctx4096"
COMPACT_PROSE_PIPELINE = "pagina-prosa-v3-qwen-instruct-ctx4096"
SUPPORTED_PIPELINES = (LEGACY_PIPELINE, PIPELINE, BLOCK_PROSE_PIPELINE, COMPACT_PROSE_PIPELINE)


@dataclass(frozen=True)
class EmbeddingProfile:
    model: str
    digest: str


def normalize(vector: list, dimensions: int = DIMENSIONS) -> tuple[float, ...]:
    if not isinstance(vector, list) or len(vector) != dimensions:
        raise ValueError("Ollama devolvió un vector con dimensión incorrecta.")
    if any(type(value) not in (int, float) for value in vector):
        raise ValueError("Ollama devolvió un vector con valores no numéricos.")
    try:
        norm = math.hypot(*vector)
    except OverflowError as exc:
        raise ValueError("Ollama devolvió un vector fuera de rango.") from exc
    if not math.isfinite(norm) or norm == 0:
        raise ValueError("Ollama devolvió un vector no finito o de norma cero.")
    return tuple(value / norm for value in vector)


def encode(vector: tuple[float, ...]) -> bytes:
    return struct.pack(f"<{DIMENSIONS}f", *vector)


def score(query: tuple[float, ...], blob: bytes) -> float:
    vector = struct.unpack(f"<{DIMENSIONS}f", blob)
    return math.sumprod(query, vector)
