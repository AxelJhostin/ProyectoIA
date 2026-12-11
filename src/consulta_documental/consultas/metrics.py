"""Timing and token counters for a query. Contains no document or prompt text."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from time import perf_counter


@dataclass
class QueryMetrics:
    submitted: float = field(default_factory=perf_counter)
    ms: dict[str, float] = field(default_factory=dict)
    usage: dict[str, int] = field(default_factory=dict)

    @contextmanager
    def phase(self, name: str) -> Iterator[None]:
        start = perf_counter()
        try:
            yield
        finally:
            self.ms[name] = round((perf_counter() - start) * 1000, 3)

    def start(self) -> None:
        self.ms["cola"] = round((perf_counter() - self.submitted) * 1000, 3)
