# Guía de trabajo

MVP en Windows, una biblioteca local. Trabaja en español y en incrementos verificables.

## Contexto mínimo

1. Ejecuta `git status --short`. Conserva los cambios previos.
2. Localiza el criterio con `rg -n 'CA-04' docs/03-requerimientos-y-reglas.md` cambiando el ID.
3. Lee el apartado relevante de `docs/05-arquitectura.md`, el código afectado y su prueba. Usa `rg` antes de abrir archivos completos.

| Tarea | Empezar por |
|---|---|
| Carga, páginas, borrado | `src/consulta_documental/documentos/`, CA-01 a CA-03 y CA-11 a CA-12 |
| Recuperación y citas | `src/consulta_documental/consultas/`, CA-04 a CA-09 |
| SQLite, PDF y Ollama | `src/consulta_documental/infraestructura/`, CA-05, CA-10 a CA-14 |
| HTTP e interfaz | `src/consulta_documental/api/`, `web/`, contrato HTTP, CA-15 y CA-16 |
| Convenciones o pruebas | `docs/12-estandares.md`, `tests/`, `pyproject.toml` |
| Experimentos | `docs/02-viabilidad-y-poc.md` y el resumen solicitado |

El brief es histórico. Reserva su lectura y los JSON/JSONL completos de `poc/resultados/` para consultas puntuales. El usuario ejecuta los benchmarks de Ollama salvo petición expresa.

## Invariantes y cierre

- Loopback, recursos locales, un trabajo pesado activo. Datos privados y pesos fuera del repositorio.
- Filtra selección y revisiones listas antes del top-k. Revalida al publicar. Cita solo rangos enviados. Distingue abstención, conflicto y error.
- Mantén el producto independiente de `poc/`. Respeta las autorizaciones del propietario para instalar dependencias, crear commits y publicar.
- Con herramientas disponibles, ejecuta la prueba afectada, luego `python -m pytest -q`, `ruff check src tests` y `ruff format --check src tests`. Revisa el diff y los archivos nuevos.
- Resume cambios, pruebas ejecutadas y pendientes. Actualiza solo el documento que gobierna la decisión modificada.
