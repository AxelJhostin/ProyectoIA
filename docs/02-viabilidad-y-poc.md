# PoC de consulta documental en Windows

**Decisión aprobada.** Adoptar como base del MVP un servicio local con `pypdf` para PDF textuales sencillos, SQLite para evidencia y vectores, búsqueda exacta restringida a la selección y Ollama para embeddings y generación. Mantener `qwen3:8b` con citas literales como referencia provisional. La PoC verificó la procedencia y el aislamiento en los casos ensayados. También encontró fallos de generación y poco margen de RAM que impiden dar por aceptada la consulta documental del producto.

## Última comparación de generación

**Resultado del 10 de diciembre de 2026.** Ambas versiones acertaron 20 de 27 preguntas (74,1 %). El ajuste final corrigió A1, P4, N5 y T1, y perdió C1–C4. Conservar como referencia la versión anterior de una llamada, identificada por `ADJUSTED` en [confirmar.py](../poc/confirmar.py). La variante extractiva queda como experimento. La decisión se basa en la pérdida de sensibilidad ante contradicciones explícitas, un requisito de CA-09.

| Indicador | Nuevas, anterior → final | Regresión, anterior → final | Total, anterior → final |
|---|---:|---:|---:|
| Aciertos | 10/12 → 11/12 | 10/15 → 9/15 | 20/27 → 20/27 |
| Falsos conflictos sobre preguntas sin conflicto | 1/9 → 0/9 | 4/11 → 1/11 | 5/20 → 1/20 |
| Conflictos reales correctamente resueltos | 3/3 → 3/3 | 4/4 → 0/4 | 7/7 → 3/7 |
| Abstenciones correctas | 4/4 → 4/4 | 3/5 → 4/5 | 7/9 → 8/9 |
| Respuestas correctas con evidencia sin conflicto | 3/5 → 4/5 | 3/6 → 5/6 | 6/11 → 9/11 |

Se revisaron los 54 registros, los hashes del código de la prueba final y de ambos conjuntos de preguntas, la pertenencia de citas al contexto y la correspondencia con los pasajes esperados. Los 15 registros anteriores de regresión se reutilizaron. Se ejecutaron 39 consultas nuevas, con los pasajes fijados antes de generar. En las 12 preguntas nuevas, la mediana de generación pasó de 2,90 a 2,12 s (aproximadamente 27 % menos). El tiempo excluye la recuperación y la carga inicial. Fue una ronda sobre datos sintéticos. Los totales son descriptivos y combinan casos conocidos con preguntas nuevas.

- C1, C2 y C4 contienen dos citas correctas con valores distintos. El indicador `incompatibles` fue falso. La respuesta muestra ambos valores pero omite advertir del desacuerdo.
- En C3, la cita reproduce «nueve días naturales» y el valor generado es «9». La comparación literal del campo auxiliar provocó un error. El texto literal y la representación numérica requieren comprobaciones diferentes.
- En N2, las dos variantes usaron precios de renovación para preguntar por una primera compra. A4 y P1 continuaron como abstenciones indebidas. Los resultados muestran que una cita auténtica puede ser irrelevante y que el modelo tiene dificultades con algunas paráfrasis.

Evidencia reproducible en el [resumen por pregunta](../poc/resultados/ultima-prueba/resumen.md), los [registros con salidas originales](../poc/resultados/ultima-prueba/resultados.json) y los casos de [regresión](../poc/generacion/confirmacion.json) y [confirmación final](../poc/generacion/ultima_prueba.json). Las implicaciones para el producto están en la [arquitectura aprobada](05-arquitectura.md).

## Resultados de la PoC inicial

Cada fila contiene 14 consultas reales. Un acierto exige el estado esperado, el dato, las páginas de referencia y citas literales válidas. Una abstención válida requiere estado de evidencia insuficiente y lista de citas vacía. La revisión de las respuestas complementa la comprobación automática. Los enlaces contienen los resultados por consulta; en el mismo directorio está `memoria.jsonl` con las muestras del sistema.

| Modelo y contrato | Casos correctos | Abstenciones válidas sobre 4 esperadas | Tiempo total p50 / p95 | Pico RAM sistema / VRAM dedicada |
|---|---:|---:|---:|---:|
| [Qwen3 8B, literal](../poc/resultados/8b/resultados.json) | **11/14** | **4/4** | **1,89 / 21,03 s** | **15,47 / 7,60 GiB** |
| [Qwen3 4B, literal](../poc/resultados/4b/resultados.json) | 4/14 | 4/4 | 1,75 / 11,87 s | 12,77 / 5,42 GiB |
| [Qwen3.5 4B, literal](../poc/resultados/q35-4b/resultados.json) | 2/14 | 0/4 | 2,40 / 19,68 s | 13,58 / 5,95 GiB |
| [Qwen3 8B, referencias de línea](../poc/resultados/8b-referencias/resultados.json) | 8/14 | 0/4 | 1,75 / 24,99 s | 15,79 / 7,51 GiB |
| [Qwen3 4B, referencias de línea](../poc/resultados/4b-referencias/resultados.json) | 0/14 | 0/4 | 1,61 / 2,54 s | 13,72 / 5,45 GiB |

**Extracción y recuperación.** Las seis páginas coincidieron con el contenido de referencia, incluidos acentos, códigos y folios. Extraer ambos PDF llevó entre 9,6 y 15,1 ms por configuración. En cada serie entraron al contexto los 12 de 12 pasajes esperados al contar las dos rondas y ambas fuentes de la discrepancia. Todos los candidatos devueltos pertenecieron a la selección. Las distintas apariciones de un mismo pasaje en rondas repetidas cuentan en ese 12/12.

**Respuestas del 8B con citas literales.** Las dos rondas acertaron el dato directo y la clave cuando B estaba seleccionada. Se abstuvieron al preguntar por la clave con A sola y por una tasa inexistente con A+B. La paráfrasis sobre «carpetas» recuperó en primer lugar el pasaje «Los expedientes cerrados se guardan en el armario Fresno», pero el modelo se abstuvo ambas veces. En la primera ronda comunicó correctamente el conflicto de 17 y 23 días hábiles, citando las dos páginas. En la segunda alcanzó el límite de 384 tokens con JSON incompleto. En conjunto, las siete respuestas sustantivas aceptadas contenían ocho citas verificables. Los tres fallos fueron dos abstenciones indebidas y una salida inválida.

**Cita literal y respaldo semántico.** En la variante por referencias el 8B llegó a responder que la clave de devolución era «17 días hábiles». La cita apuntaba a una frase auténtica sobre plazos en A. En la variante literal el 4B llegó a describir el conflicto correcto, pero cambió el identificador `B-2` por `B- 2`. El Qwen3.5 4B expresó verbalmente que faltaba información en los casos negativos, pero añadió objetos de cita vacíos que incumplen el contrato. Esto explica parte de la diferencia entre los aciertos y las respuestas que pueden sonar razonables al leerlas.

### Latencia y memoria para dimensionar el MVP

- **Ingestión.** En la serie base del 8B, con Ollama inicialmente sin modelos residentes, el lote de seis embeddings tardó 4,14 s. En las otras series el embedding ya estaba residente y el lote tardó 0,25–0,27 s. Persistir el índice inicial llevó 22,6 ms y el archivo SQLite ocupó 36 KiB. La búsqueda exacta del 8B tuvo una mediana de 0,56 ms sobre seis páginas.
- **Primera consulta y consultas calientes.** Con el 8B literal, la primera consulta tardó 21,03 s, incluidos 18,01 s de carga del generador reportados por Ollama. En las 12 consultas precedidas por una lectura de `/api/ps` con ambos modelos residentes, la mediana total fue 1,87 s y el p95 fue 11,36 s. La consulta más lenta de ese grupo fue la salida truncada. En el conjunto de 14, las medianas por etapa fueron 69 ms de embedding, 0,56 ms de búsqueda y 1,81 s de generación. Las medianas de etapas no se suman para calcular la mediana total.
- **Muestreo.** El monitor registró RAM física del sistema (total visible menos disponible) y memoria dedicada y compartida agregada de los adaptadores Windows. El intervalo máximo entre muestras fue 1,02 s redondeando hacia arriba. En la serie 8B literal, la RAM pasó de 9,61 a un pico de 15,47 GiB, la dedicada de 1,29 a 7,60 GiB y la compartida de 0,12 a 0,98 GiB. Son picos observados del equipo completo; incluyen escritorio, controlador y otras aplicaciones. Pueden perderse picos entre muestras. El working set de procesos cuyo nombre empieza por `ollama` tampoco representa todo el uso del motor ni su VRAM.
- **Comparabilidad.** Cada generador comenzó descargado de memoria en su primera serie literal, pero solo el ensayo inicial 8B arrancó también con el embedding descargado. El 4B por referencias arrancó con ambos modelos residentes. Los agregados incluyen esas diferencias. El p95 se calcula por rango más próximo y coincide con el máximo para 14 observaciones. Los prompts observados abarcaron 252–392 tokens entre configuraciones. Los resultados no determinan la latencia de un prompt de 4096 ni la capacidad de una biblioteca grande.

## Consecuencias para la arquitectura

| Decisión | Motivo observado y límite |
|---|---|
| Conservar `pypdf`, original inmutable y localizador de página física | Se reconstruyeron los pasajes en estos dos PDF. Requerir una nueva evaluación para columnas, tablas complejas, documentos largos o escaneos. Para fragmentos mayores, conservar bloque y rango además de página. |
| SQLite con búsqueda exacta y filtro antes de top-k | La etapa de búsqueda fue pequeña frente a la inferencia y respetó la selección. Reconsiderar NumPy o un índice especializado cuando se mida el volumen del corpus. La búsqueda híbrida sigue siendo un experimento académico; ninguno de los tres fallos del 8B base se debió a ausencia del pasaje en el contexto. |
| Mantener una sola tarea pesada a la vez y `qwen3:8b` como referencia | Fue la configuración con más casos completos. La VRAM dedicada y la RAM del sistema llegaron cerca de la capacidad instalada. Medir otra vez con navegador, servicio y documentos representativos antes de comprometer concurrencia, residencia permanente o tiempo de respuesta. |
| Validar antes de presentar; mostrar siempre el pasaje y la página | Rechazar JSON incompleto, IDs ajenos y extractos alterados. Mostrar la salida inválida como fallo recuperable. Medir adicionalmente relación afirmación–evidencia, coherencia entre estado y respuesta, y abstenciones incorrectas. La abstención y el fallo técnico requieren estados distintos en la UI. |
| Mantener provisional la decisión de generación | Congelar la serie literal como referencia de regresión. Probar cambios de instrucciones o contrato con casos de desarrollo y validar sobre preguntas reservadas, en particular paráfrasis, conflictos y datos exclusivos de otro documento. Evitar elegir un modelo de menor tamaño solo por su consumo. |

La PoC aportó evidencia parcial para CA-03, CA-04, CA-06, CA-07, CA-09 y CA-14 de la [especificación](03-requerimientos-y-reglas.md). CA-09 resultó inestable con el contrato de referencia. Quedan por validar la navegación a la página desde el navegador, los bloques multipágina, la recuperación tras caídas, el borrado concurrente, el recorrido con Internet desconectado y los límites a volumen representativo. El ensayo solo usó HTTP de loopback y archivos locales.

## Qué se midió

Dos circulares sintéticas de tres páginas cada una, con texto seleccionable en español. La página física 1 lleva el folio impreso 41. Las circulares discrepan deliberadamente sobre el plazo de entrega del mismo ciclo, bajo las mismas condiciones. Solo la circular B contiene la clave de devolución. Los documentos autorizados para la evaluación académica, la rúbrica y la fecha de entrega siguen pendientes.

Se fijaron las preguntas, selecciones, páginas esperadas, datos y estados en [casos.json](../poc/casos.json) antes de la primera inferencia. Cada configuración se ejecutó dos veces sobre los mismos siete casos. Las repeticiones sirven para detectar variación y medir latencia. Hay siete situaciones distintas. Las variantes exploratorias se eligieron al observar fallos en estos casos, por lo que hará falta evaluación con documentos y preguntas reservados.

### Recorrido reproducido

1. Se generaron los dos PDF y se renderizaron sus seis páginas para revisar títulos, líneas, acentos y folios. Se cotejó el texto extraído por `pypdf` con las líneas originales y la página física de cada PDF. Los hashes quedaron registrados.
2. Cada página breve formó un fragmento. Ollama generó seis embeddings en un lote con `qwen3-embedding:0.6b`, truncado desactivado y dimensión observada de 1024. Para la pregunta se usó una instrucción de búsqueda. Se normalizaron los vectores, se persistieron como `float32` y se cerró y reabrió SQLite antes de consultar.
3. La búsqueda restringió documentos en SQL y ordenó por producto escalar de vectores normalizados. Se enviaron los primeros dos pasajes. La pregunta sobre la clave se repitió seleccionando A, B y A+B. Con A+B los primeros dos resultados fueron B-3 y B-1. Con A sola llegaron A-2 y A-1, sin información de B.
4. El contrato inicial pide un estado, una respuesta y citas con ID de página y texto literal. Se comprobó que el ID estaba en el contexto y que el texto aparecía en el pasaje. Se reabrieron los PDF para cotejar los pasajes. Tres controles negativos rechazaron un ID inventado, un ID real excluido del contexto y un texto cambiado sobre una página válida.
5. Como alternativa, se asignaron referencias temporales a líneas del contexto y se resolvió el texto de cada cita desde la aplicación. La variante cambió el esquema y las instrucciones conjuntamente. Los resultados describen ese contrato completo.

### Equipo y parámetros

Windows 11 Pro, Ryzen 5 5600G, Radeon RX 6600 de 8 GB, controlador `32.0.21045.29003` y 16 GB de RAM instalada. Ollama `0.40.21`. Python aislado del proyecto `3.12.16`, `pypdf 6.21.4` y SQLite `3.53.1` del runtime disponible en Codex. ReportLab `4.4.9` se usó solo para crear las muestras y Poppler para inspección. Se reutilizaron los paquetes y los modelos instalados.

Generación secuencial por loopback, contexto 4096, máximo de salida 384 tokens, temperatura 0, semilla 42, `think=false` y residencia solicitada de 5 minutos. Los digests, la cuantización, los tokens, los tiempos internos de Ollama en nanosegundos, los tiempos de pared en milisegundos, las respuestas y el inventario residente están en los JSON de cada ejecución.

## Cómo reproducir y auditar

Desde la raíz del proyecto, en Windows, con Ollama local activo y un Python con `pypdf==6.21.4` disponible. Los PDF ya están incluidos. El muestreo usa PowerShell y los contadores CIM de Windows. Elegir una carpeta nueva por ejecución preserva la evidencia anterior.

```powershell
python -I -B poc/ensayo.py --model qwen3:8b --modo literal --rounds 2 --out poc/resultados/repeticion-8b
python -X utf8 -B poc/verificar.py poc/resultados/repeticion-8b
```

Para comparar, cambiar `--model` o `--modo` y el directorio de salida. El verificador también audita resultados ya guardados con Ollama apagado. Para regenerar los PDF opcionalmente, ejecutar `python -I -B poc/fixtures.py` con ReportLab disponible. La base SQLite temporal se elimina al terminar. Los archivos de resultados conservan todos los pasajes y mediciones necesarios para auditar el ensayo.
