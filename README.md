# Consulta documental local

Proyecto académico de una aplicación web en Windows para consultar PDF en español mediante modelos locales y verificar las respuestas en sus páginas de origen. El nombre comercial sigue pendiente.

**Estado al 10 de diciembre de 2026.** El MVP pasó la aceptación offline en Windows con 10 de 10 comprobaciones y 7 de 7 consultas válidas. La biblioteca carga, conserva, extrae e indexa PDF textuales. La consulta usa el índice vectorial de SQLite y los modelos locales de Ollama. Las citas abren el PDF en su página física. [Informe de aceptación](docs/13-aceptacion-windows.md#resultado-verificado)

El botón «Eliminar» pide confirmación y deshabilita el acceso al documento y sus citas desde el inicio. Cuando falle una extracción, una indexación o un borrado, la biblioteca muestra el estado y ofrece un reintento.

pypdf sigue siendo el extractor del MVP. La primera comparación con tres PDF reales mostró que Docling conserva algunas filas de tablas con mayor claridad, con un coste mayor en tiempo y memoria. Queda pendiente medir el efecto sobre la recuperación de evidencia en preguntas tabulares. [Comparación de extractores](docs/14-comparacion-extractores.md#primera-corrida-con-pdf-reales)

## Arrancar en Windows

Desde la raíz, con Python 3.13 y uv disponibles. El primer comando prepara el entorno desde el archivo de bloqueo. Con el entorno preparado, se puede arrancar con el segundo comando y abrir [la biblioteca](http://127.0.0.1:8000/).

```powershell
uv sync --locked --python 3.13
.\.venv\Scripts\python.exe -m uvicorn --app-dir src --factory consulta_documental.api.app:create_app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Carga `poc/pdf/circular-A.pdf`, espera «Texto extraído» y abre «Ver texto por página». El folio impreso 41 corresponde a la primera página física. Para abrir el PDF completo o saltar a esa página, usa el enlace mostrado por la biblioteca.

Los PDF y SQLite se guardan en `%LOCALAPPDATA%\ConsultaDocumental`. Para una biblioteca independiente, establece `CONSULTA_DATA_DIR` en una carpeta distinta antes de arrancar. Ollama puede estar apagado durante la carga y extracción. «Comprobar conexión» lee el inventario local de modelos.

## Comprobar el índice con Ollama

En Windows PowerShell 5.1 o PowerShell 7, desde la raíz. Comprueba que la lista incluye `qwen3-embedding:0.6b`. Para separar los datos de prueba de tu biblioteca habitual, inicia el servidor con un directorio temporal nuevo.

```powershell
ollama list
$env:CONSULTA_DATA_DIR = Join-Path $env:TEMP ("consulta-indice-" + [guid]::NewGuid().ToString("N"))
.\.venv\Scripts\python.exe -m uvicorn --app-dir src --factory consulta_documental.api.app:create_app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

En otra terminal, también desde la raíz, carga e indexa dos PDF sintéticos y ejecuta tres búsquedas con `top_k=1`.

```powershell
./scripts/verificar-indice.ps1
```

La fila A debe devolver un fragmento de A y la fila B uno de B. AB muestra cuál obtuvo mayor similitud. «ContieneClave» indica si el pasaje trae `ZAFIRO-482`, que solo aparece en B. Esta comprobación usa únicamente el modelo de embeddings.

### Comprobar respuestas y citas

Con el servidor reiniciado y `qwen3:8b` disponible, ejecuta en la segunda terminal:

```powershell
.\scripts\verificar-indice.ps1 -Respuestas
```

El script prepara los dos PDF sintéticos y pregunta por la clave. A debe producir `insuficiente` con cero citas. B debe responder `ZAFIRO-482` y citar la página física 3 de B. La columna «Valida» comprueba ambos resultados. También puedes seleccionar los PDF ya indexados y escribir la pregunta desde la biblioteca.

## Ubicación del trabajo

| Ruta | Responsabilidad |
|---|---|
| [src/consulta_documental](src/consulta_documental/) | Paquete Python del MVP. `api` expone HTTP, `documentos` gestiona el archivo y sus revisiones, `consultas` procesa preguntas, `infraestructura` conecta los recursos locales. |
| [web](web/) | Interfaz del navegador servida por FastAPI. |
| [tests](tests/) | Pruebas unitarias y de integración del producto. |
| [scripts](scripts/) | Comprobación del índice, aceptación en Windows y comparación de extractores. |
| [poc](poc/) | Experimentos reproducibles, PDF sintéticos y resultados de referencia. |
| [docs](docs/) | Requisitos, decisiones y evidencia técnica. |
| [AGENTS.md](AGENTS.md) | Mapa breve para trabajar por tarea con Codex. |

## Documentación vigente

- [Aceptación en Windows sin Internet y con mediciones](docs/13-aceptacion-windows.md)
- [Comparación de pypdf y Docling con PDF reales](docs/14-comparacion-extractores.md)
- [Requisitos y 16 escenarios de aceptación](docs/03-requerimientos-y-reglas.md)
- [Arquitectura, almacenamiento y contrato HTTP](docs/05-arquitectura.md)
- [Estándares de código y pruebas](docs/12-estandares.md)
- [Resultados y reproducción de la PoC](docs/02-viabilidad-y-poc.md)

El [brief inicial](PROYECTO_IA_LOCAL_BRIEF_CODEX.md) conserva el contexto histórico. Las decisiones aprobadas posteriores prevalecen. El paquete `consulta_documental` es un identificador técnico.
