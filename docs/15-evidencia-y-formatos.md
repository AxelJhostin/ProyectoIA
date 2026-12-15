# Ensayos de recuperación de evidencia y formatos de contexto

Los dos ensayos se ejecutan por separado con el entorno habitual del MVP. El primero reutiliza las salidas de pypdf y Docling del 10 de diciembre. El segundo usa pasajes sintéticos fijos. Los resultados quedan en `local/`.

La corrida del 14 de diciembre de 2026 usó Ollama 0.40.22, `qwen3-embedding:0.6b` y `qwen3:8b`. Los informes y los identificadores de los modelos quedaron en `local/ensayos-ollama-20261214-201436/`.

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

### Ranking con Ollama

| Exportación y segmentación | Evidencia en top‑1 | Evidencia en top‑2 | Tablas en top‑2 | Controles en top‑2 | MRR de evidencia |
|---|---:|---:|---:|---:|---:|
| pypdf por bloques | 1/6 | 1/6 | 1/4 | 0/2 | 0,167 |
| pypdf con página compactada | 2/6 | 5/6 | 4/4 | 1/2 | 0,583 |
| Docling por bloques | 3/6 | 3/6 | 3/4 | 0/2 | 0,550 |
| Docling con página compactada | 2/6 | 3/6 | 3/4 | 0/2 | 0,493 |

pypdf compactado recuperó las cuatro referencias de tablas y el pie de captura. Su caso pendiente fue el del cuaderno de clasificación, donde la página conservó los términos pero el corte los separó. Docling por bloques ubicó tres referencias tabulares en primer lugar. La pregunta sobre afinidad por IP quedó fuera de sus dos primeros resultados con ambas segmentaciones.

**Decisión.** Conservar pypdf y comparar la compactación por página como variante en el ensayo de recuperación híbrida. Antes de llevarla al producto, comprobar la correspondencia de rangos normalizados con las citas y repetir sobre más preguntas. Tres de las cuatro preguntas tabulares comparten una página, por lo que el resultado puede depender de cómo se segmentó esa tabla.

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

### Generación con Ollama

| Formato | Casos válidos | Tokens de entrada | Tokens de salida | Casos con reintento |
|---|---:|---:|---:|---:|
| JSON actual | 4/4 | 1273 | 291 | 0 |
| Texto plano | 4/4 | 1227 | 347 | 1 |
| Markdown | 4/4 | 1273 | 338 | 0 |
| XML | 4/4 | 1354 | 380 | 1 |
| JSON con metadatos | 3/4 | 1322 | 326 | 1 |

Los totales de tokens suman los contadores del último intento de cada caso, incluida la generación que después rechazó el validador. El ensayo no registra el consumo del primer intento cuando hay reintento. La consulta inicial, en JSON, duró 20,68 s, de los que Ollama atribuyó 17,66 s a carga. Las demás consultas fueron de 1,68 a 7,18 s, incluidos tres reintentos. El orden y la carga inicial limitan la comparación de latencia entre formatos.

Los cinco formatos se abstuvieron sin citas. JSON con metadatos falló en la pregunta de conflicto porque devolvió una cita que no coincidía con el pasaje enviado. En la paráfrasis, texto plano, XML y JSON con metadatos incluyeron restos de formato en el texto visible aunque pasaron las comprobaciones automáticas del contenido. Texto plano ahorró 46 tokens de entrada frente al JSON actual, con 56 tokens más de salida y un reintento.

**Decisión.** Conservar el JSON actual para el generador. Cumplió los cuatro casos con el menor total de tokens de salida y respuestas legibles. La comparación cubre cuatro preguntas sintéticas sobre pasajes fijos. Los resultados no sustituyen la evaluación de generación con evidencia recuperada del corpus definitivo.

## 3. Recuperación híbrida

Se mantuvieron los tres PDF de pypdf y se ampliaron de seis a doce las preguntas anotadas antes del ranking. Se añadieron tres preguntas con términos exactos y tres paráfrasis sobre otras páginas. Los dos conjuntos de fragmentos, por bloques y con página compactada, se evaluaron por separado. Dentro de cada conjunto, los tres métodos recibieron las mismas preguntas, fragmentos y selecciones.

- **Vectorial** usa `qwen3-embedding:0.6b`, con la instrucción y la similitud del MVP.
- **BM25** usa SQLite FTS5 en memoria, con un índice por selección, tokenizador `unicode61` y los términos de la pregunta unidos por `OR` tras quitar palabras funcionales frecuentes. Ordena de menor a mayor puntuación, según la convención de FTS5. [Manual de SQLite FTS5](https://www.sqlite.org/fts5.html#the_bm25_function)
- **RRF** combina los primeros 20 resultados de cada método. Suma `1 / (60 + rango)` por aparición y ordena por el total. Un fragmento que no aparece en una lista aporta cero por esa lista. [Artículo original sobre RRF](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf)

La comprobación de aislamiento usa una coincidencia exacta en un documento excluido. En el ensayo, los documentos de cada pregunta son los únicos candidatos y la única fuente de estadísticas léxicas. Se mide el rango del primer fragmento con los términos anotados en la página física esperada. La latencia de consulta incluye el embedding cuando se usa, después de calentar el modelo. Excluye la preparación de los índices, el arranque y la generación de respuestas.

### Resultados de recuperación híbrida

La corrida del 14 de diciembre de 2026 usó Ollama 0.40.22 y SQLite 3.50.4. Los resultados por pregunta y los datos del motor quedaron en `local/hibrida-20261214-202137/`.

| Segmentación | Método | Evidencia en top‑1 | Evidencia en top‑2 | MRR de evidencia | Mediana por consulta |
|---|---|---:|---:|---:|---:|
| Bloques | Vectorial | 1/12 | 2/12 | 0,1261 | 75,464 ms |
| Bloques | BM25 | 0/12 | 1/12 | 0,0542 | 0,149 ms |
| Bloques | RRF | 2/12 | 2/12 | 0,1696 | 75,706 ms |
| Página compactada | Vectorial | 4/12 | 7/12 | 0,5333 | 52,025 ms |
| Página compactada | BM25 | 2/12 | 2/12 | 0,3318 | 0,098 ms |
| Página compactada | RRF | 4/12 | 7/12 | 0,5250 | 52,162 ms |

Compactar la página redujo los fragmentos de 972 a 101 y aumentó de 4 a 11 las preguntas con todos sus términos de referencia juntos en un fragmento. Con esa segmentación, la búsqueda vectorial recuperó 4/4 preguntas tabulares y 0/3 paráfrasis nuevas. RRF llevó 2/3 paráfrasis al top‑2 y bajó a 2/4 en tablas. Los dos métodos acertaron las mismas 2/3 preguntas exactas y 1/2 controles. RRF recuperó la página correcta en 10/12 casos y el fragmento anotado en 7/12.

**Decisión.** Mantener la búsqueda vectorial del MVP. El mayor avance observado vino de la segmentación y RRF cambió qué preguntas aciertan sin aumentar el total. La compactación merece validación de rangos y citas antes de integrarse. Los resultados se limitan a doce preguntas sobre tres PDF, con coincidencia de términos como medida de recuperación. La clasificación manual del sustento de cada cita y la evaluación con el corpus definitivo quedan pendientes.

Para repetir la comparación con Ollama abierto y los mismos PDF en PowerShell 5.1:

```powershell
Set-Location 'D:\Proyectos\ProyectoIA'
$salida = '.\local\hibrida-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.json'
.\.venv\Scripts\python.exe -X utf8 -B .\scripts\evaluar-evidencia.py --extraccion .\local\extractores-20261210-205952 --casos .\local\casos-hibrida-20261214.json --salida $salida --hibrida
```

### Validación de rangos y citas

El 14 de diciembre de 2026 se reabrieron los tres PDF originales, se verificaron sus hashes y se reconstruyó el texto de sus 50 páginas físicas. Para cada carácter compactado se guardó qué tramo de texto original lo produjo. Un espacio compactado abarca el intervalo de espacios o saltos de línea que lo originó. Así se reconstruyeron los 101 fragmentos del ranking. En los 101, usar directamente el rango compactado sobre el original produjo un texto distinto.

Se reutilizó el top‑2 vectorial de las 12 preguntas y se aplicaron el presupuesto de contexto y el validador de citas del MVP con salidas controladas. Se compararon dos formas de enviar cada fragmento. Una envía el texto compactado y proyecta la cita validada al original. La otra envía el tramo literal completo y usa sus rangos directos.

| Comprobación | Compactado con mapa | Tramo literal completo |
|---|---:|---:|
| Candidatos del top‑2 que entraron al contexto y pasaron la prueba de cita | 23/24 | 20/24 |
| Fragmentos de referencia que entraron y dieron una cita verificable | 7/7 | 5/7 |

Trece de las 23 citas compactadas atravesaron más de un bloque original dentro de la misma página. En el tramo literal, el presupuesto dejó fuera dos referencias de la tabla del informe. El cotejo visual verificó esa tabla en la página física 3 y comprobó la distinción entre página física y folio impreso en el cuaderno, donde la hoja 26 muestra el folio 18.

**Decisión.** La variante puede pasar a validación de integración con un mapa de rangos y procedencia para varios bloques de la misma página. El MVP usa un solo identificador de bloque por cita actualmente. Antes de habilitar la compactación, hay que definir cómo expondrá esos bloques y comprobar que la salida de Ollama y el enlace al visor funcionen con ese recorrido. Este ensayo verifica el texto extraído, los rangos y dos páginas renderizadas. Las citas controladas no miden la calidad de generación.

Informe reproducible en `local/cotejo-rangos-20261214/resultado-final.json`. Desde PowerShell 5.1, con los mismos archivos:

```powershell
$salida = '.\local\rangos-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.json'
.\.venv\Scripts\python.exe -X utf8 -B .\scripts\verificar-rangos-compactados.py --extraccion .\local\extractores-20261210-205952 --ranking .\local\hibrida-20261214-202137\resultado.json --casos .\local\casos-hibrida-20261214.json --salida $salida
```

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

Para repetir la cobertura y los tamaños sin invocar Ollama, omite `--ollama` y usa nombres de salida nuevos. Al revisar otra corrida, compara los aciertos del top‑2 por pregunta, las pérdidas de los controles y las regresiones de conflicto o abstención respecto al JSON actual.
