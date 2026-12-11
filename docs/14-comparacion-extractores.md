# Comparación de pypdf y Docling en Windows

La línea base es la función de extracción del MVP con `pypdf==6.21.4`. El candidato es Docling 2.158.0 con CPU, cuatro hilos de inferencia, OCR desactivado y reconocimiento de estructura de tablas. La primera ronda compara extracción y procedencia. Los efectos sobre el índice y las respuestas se evalúan después con pasajes anotados. [Paquete Docling en PyPI](https://pypi.org/project/docling/2.158.0/) · [Opciones de Docling](https://docling-project.github.io/docling/reference/pipeline_options/)

## Primera corrida con PDF reales

El 10 de diciembre de 2026 se compararon un formulario de proyecto (9 páginas), un informe práctico de NGINX (10 páginas) y un cuaderno de clasificación (31 páginas). Cada motor terminó las seis conversiones de dos rondas y mantuvo las 50 páginas físicas. El informe original está en `local/extractores-20261210-205952/` por tratarse de documentos del propietario.

| Extracción en la segunda ronda | pypdf | Docling |
|---|---:|---:|
| PDF-01, formulario | 0,3928 s | 84,5336 s |
| PDF-02, informe | 0,2768 s | 9,1681 s |
| PDF-03, cuaderno | 0,7549 s | 35,7512 s |
| Mediana de los tres PDF | 0,3928 s | 35,7512 s |
| Pico de memoria residente del proceso | 75,66 MiB | 1933,17 MiB |
| Páginas con salida de texto | 49/50 | 46/50 |

En este corpus, la mediana de Docling fue unas 91 veces mayor y el pico de memoria del proceso unas 25,6 veces mayor. Los conteos de páginas con texto incluyen encabezados y pies. No miden por sí solos la evidencia útil.

### Cotejo con páginas originales

| Página física | Hallazgo |
|---|---|
| PDF-02, página 3 | Docling mantuvo el título «Resultados medidos» y la fila de `Least Connections` con `5259,01` solicitudes por segundo, `0,951` ms y cero fallos bajo sus encabezados. pypdf recuperó las cifras, pero quedaron dispersas en líneas de texto. |
| PDF-02, páginas 6 y 8 | En la página 6, pypdf conservó el pie textual de la captura sobre el bloque `upstream`. Docling dejó la página sin texto exportado. La página 8 contiene una captura y ambos resultados quedaron vacíos con OCR desactivado. |
| PDF-01, página 5 | Docling conservó en una fila la meta «3 documentos» asociada al plan de trabajo y arquitectura. pypdf recuperó el valor en una línea aparte. La consola de Docling también advirtió, en ambas rondas del PDF-01, que descartó dos celdas de una tabla. El aviso queda sin asociar a una página específica. |
| PDF-03, página 18 | Docling marcó «Matriz de confusión y métricas» como encabezado. La tabla Markdown de esa zona incluyó texto de código en una fila de métricas. Reconocer la estructura no garantizó una transcripción fiel. |
| PDF-03, páginas 25 y 31 | Docling produjo salida vacía. pypdf conservó el encabezado y folio impresos. En la página 25 el contenido principal son gráficas y en la 31 solo hay elementos marginales. |

**Decisión de partida.** Conservar pypdf como extractor predeterminado del MVP. Docling justifica un ensayo selectivo en páginas con tablas verificables, como la página 3 del informe. Cualquier integración requiere comprobar la relación entre dato, fila y encabezado en el original y medir si mejora la recuperación con la misma pregunta. El cotejo fue selectivo. Quedan pendientes la anotación completa del corpus y la evaluación de recuperación. Un estado de conversión exitoso o una tabla detectada no constituyen por sí solos una prueba de fidelidad.

## 1. Preparar el corpus

Copia entre tres y cinco PDF reales autorizados en `local\corpus-extractores`. Incluye un documento académico a dos columnas, uno con tablas y un manual con títulos o folios impresos distintos de la página física. Si puedes, añade un PDF mixto con alguna página sin capa de texto. Usa archivos de hasta 50 páginas para la primera corrida.

Desde PowerShell 5.1:

```powershell
Set-Location 'D:\Proyectos\ProyectoIA'
New-Item -ItemType Directory -Force -Path .\local\corpus-extractores | Out-Null
```

En cada original, anota una página y un pasaje de referencia para cada aspecto pertinente. Para columnas, anota qué párrafo debe preceder a cuál. Para tablas, registra un encabezado, una fila y su valor. Usa el número de hoja que muestra el visor para la procedencia. Puedes completar `revision.csv` después conservando las referencias escogidas antes del ensayo.

## 2. Preparar Docling con Internet

El entorno experimental vive en `local\docling-env`. La instalación necesita descargar los paquetes y los dos modelos de extracción. `layout` permite identificar bloques y su orden, y `tableformer` reconstruye la estructura de tablas. Ollama y la biblioteca del MVP se pueden mantener cerrados durante la medición.

```powershell
uv venv --python 3.13 .\local\docling-env
uv pip install --python .\local\docling-env\Scripts\python.exe --torch-backend cpu 'docling==2.158.0' 'pypdf==6.21.4'
.\local\docling-env\Scripts\docling-tools.exe models download layout tableformer --output-dir .\local\docling-models
```

Avanza cuando los tres comandos terminen correctamente. La descarga se realiza antes de proporcionar los PDF a Docling. El ensayo usa rutas locales, los pesos prefijados, servicios remotos desactivados y modo offline de Hugging Face. Puedes desconectar Internet antes de medir. [Preparación offline de Docling](https://docling-project.github.io/docling/usage/advanced_options/#model-prefetching-and-offline-usage) · [uv y PyTorch](https://docs.astral.sh/uv/guides/integration/pytorch/)

## 3. Ejecutar y revisar

```powershell
$salida = Join-Path 'local' ('extractores-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
.\local\docling-env\Scripts\python.exe -X utf8 -B .\scripts\comparar-extractores.py --corpus .\local\corpus-extractores --modelos .\local\docling-models --salida $salida --repeticiones 2
Get-Content -LiteralPath (Join-Path $salida 'resumen.json') -Encoding utf8
```

El script ejecuta un proceso separado y secuencial por motor sobre el mismo manifiesto de hashes. Cada proceso reutiliza el extractor en la segunda ronda. Su primera conversión puede incluir el arranque de los modelos de Docling. Se guardan por separado los tiempos de preparación, extracción y exportación, el tiempo de CPU y el pico de memoria residente del proceso informado por Windows. Las medianas de las rondas posteriores se calculan solo sobre conversiones completas. El pico es por proceso durante toda la corrida.

| Salida | Para qué sirve |
|---|---|
| `resumen.json` | Conversiones completas, estado del proceso, mediana de extracción repetida y pico de memoria por motor. |
| `manifest.json` | Archivos, páginas físicas estimadas desde el PDF, hashes y condiciones de la prueba. |
| `pypdf/resultados.json` y `docling/resultados.json` | Estado, cobertura por página y mediciones individuales. Docling añade tablas detectadas y elementos sin procedencia. |
| `pypdf/pdf-*/pagina-*.txt` y `docling/pdf-*/pagina-*.md` | Salidas de la primera ronda para cotejo con el original. |
| `revision.csv` | Plantilla para anotar `ok`, `parcial`, `error` o `n/a` por aspecto, con página y observación. |

Una tabla detectada cuenta como correcta si conserva encabezados y valores asociados. Un párrafo se acepta como evidencia si corresponde a la página física y conserva el dato solicitado. Las páginas sin texto se documentan como límite de esta prueba. Las salidas y los PDF pueden contener datos privados y quedan en `local/`. Para revisar la comparación, basta compartir `resumen.json` y observaciones sin datos sensibles.
