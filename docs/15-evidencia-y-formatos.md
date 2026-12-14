# Ensayos de recuperación de evidencia y formatos de contexto

Los dos ensayos se ejecutan por separado con el entorno habitual del MVP. El primero reutiliza las salidas de pypdf y Docling del 10 de diciembre. El segundo usa pasajes sintéticos fijos. Los resultados quedan en `local/`.

## 1. Evidencia tabular recuperable

Se anotaron seis preguntas sobre los PDF ya comparados, cuatro tabulares y dos de control. Cada caso fija la selección, el documento y la página física esperados, y los términos que identifican el dato. Las anotaciones están vinculadas a los hashes del manifiesto en `local/casos-evidencia-20261210.json`.

La prueba aplica a ambos exportadores el segmentador del MVP con un máximo de 1000 caracteres. La variante por bloques atenúa los espacios de alineación horizontal y conserva los saltos de línea. La variante compactada unifica los espacios de la página antes de aplicar el mismo límite. Así se puede comprobar si los cambios observados también se consiguen ajustando la segmentación de pypdf.

| Exportación y segmentación | Fragmentos del índice | Tablas con términos en un fragmento | Controles con términos en un fragmento |
|---|---:|---:|---:|
| pypdf por bloques | 972 | 1/4 | 0/2 |
| pypdf con página compactada | 101 | 4/4 | 1/2 |
| Docling por bloques | 304 | 4/4 | 1/2 |
| Docling con página compactada | 117 | 4/4 | 1/2 |

Con pypdf, las seis páginas de referencia conservaron los términos buscados. Docling los conservó en cinco y perdió el pie de captura de la página 6 del informe. La cobertura tabular igualó 4/4 con pypdf compactado y Docling, aunque reunir los términos en un fragmento solo indica que este es candidato a evidencia. Para las tablas, el cotejo debe verificar que los valores pertenecen a la fila y las columnas correspondientes. [Cotejo de las salidas](14-comparacion-extractores.md#cotejo-con-páginas-originales)

Con `--ollama` se usa `qwen3-embedding:0.6b`, con la misma instrucción de consulta y la misma puntuación del MVP. El script filtra los documentos seleccionados antes de ordenar. Registra el rango de la primera página de referencia y el del primer fragmento de esa página que contiene los términos. Las salidas incluyen top‑1, top‑2 y MRR, que promedia el inverso del rango. Un caso ausente aporta cero. Los rangos de caracteres apuntan al texto experimental normalizado de la página. Las mediciones se hacen en memoria sobre las exportaciones y sirven para comparar candidatos de recuperación.

Si cambia el conjunto de PDF, prepara un JSON local con `sha256` como mapa de ID de documento a hash y una lista `casos` con `id`, `grupo`, `pregunta`, `seleccion`, `documento`, `pagina` y `terminos`. Usa los resultados de la extracción correspondiente y anota la referencia antes de ejecutar el ranking.

## 2. Formatos de contexto

La prueba fija el contenido, el orden y los identificadores de los pasajes, las instrucciones del MVP y el esquema de respuesta. Incluye una pregunta directa, una paráfrasis con un distractor de otro mes, un conflicto con dos fuentes y una pregunta que exige abstenerse. XML agrupa los pasajes bajo `fuentes`. La variante JSON con metadatos añade documento y página para medir su efecto en una comparación aparte con el JSON actual.

| Formato | Bytes UTF-8 de los cuatro mensajes de usuario |
|---|---:|
| JSON actual | 976 |
| Texto plano | 814 |
| Markdown | 942 |
| XML | 1243 |
| JSON con metadatos | 1165 |

Con `--ollama` se ejecutan 20 consultas de forma secuencial con `qwen3:8b`. Se rota el orden de formatos por caso. Cada fila registra el estado, los valores esperados, las citas literales y su procedencia, la latencia y los tokens y tiempos que informa Ollama. Los bytes de la tabla solo describen el tamaño serializado. Revisa las respuestas de cada formato y contrasta los tokens observados antes de elegir una representación. La muestra es exploratoria.

## Repetir en PowerShell 5.1

Desde Windows, con Ollama abierto y los dos modelos ya disponibles:

```powershell
Set-Location 'D:\Proyectos\ProyectoIA'
ollama list
$marca = Get-Date -Format 'yyyyMMdd-HHmmss'
$evidencia = ".\local\evidencia-$marca.json"
$contexto = ".\local\contexto-$marca.json"
.\.venv\Scripts\python.exe -X utf8 -B .\scripts\evaluar-evidencia.py --extraccion .\local\extractores-20261210-205952 --casos .\local\casos-evidencia-20261210.json --salida $evidencia --ollama
.\.venv\Scripts\python.exe -X utf8 -B .\scripts\evaluar-contexto.py --salida $contexto --ollama
(Get-Content -LiteralPath $evidencia -Raw -Encoding utf8 | ConvertFrom-Json).variantes | Select-Object motor, segmentacion, total | ConvertTo-Json -Depth 5
(Get-Content -LiteralPath $contexto -Raw -Encoding utf8 | ConvertFrom-Json).resumen | ConvertTo-Json -Depth 5
```

Para repetir la cobertura y los tamaños sin invocar Ollama, omite `--ollama` y usa nombres de salida nuevos. La primera revisión compara los aciertos del top‑2 por pregunta, las pérdidas de los controles y las regresiones de conflicto o abstención respecto al JSON actual. Los resultados con inferencia quedan pendientes.
