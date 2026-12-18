# Plan de cierre del MVP en Windows

**17 de diciembre de 2026 · Evaluación con PDF reales y Edge · Bloques como candidato a entrega.** La evaluación encontró cruces de métricas y periodos que siguen pendientes. Falta repetir la aceptación final en Windows tras corregirlos. [Evaluación con PDF reales y Edge](#evaluación-con-pdf-reales-y-edge) · [Matriz de cierre](#matriz-de-cierre)

Se trabajará una etapa a la vez. Al terminar cada una, registrar qué cambió, qué pasó, qué falló por pregunta y qué decisión se desprende de los resultados. Si una corrección rompe un control anterior, resolver la regresión antes de promoverla al MVP. Los criterios de cierre siguientes son propuestas de trabajo y se ajustarán a la rúbrica cuando esté disponible.

## 1. Reproducir y localizar los fallos

**Primer entregable.** Una prueba repetible con una ficha por pregunta. Usar los PDF actuales, la misma selección, los mismos modelos y una biblioteca aislada. Partir de las dos consultas del ensayo guardado en `local/integracion-rangos-20261214-205926/comparacion.json`. Comparar el índice por bloques con la compactación optativa. [Antecedentes de integración](05-arquitectura.md#evolución-posterior-al-mvp)

| Caso inicial | Resultado esperado |
|---|---|
| Preguntar por rendimiento y media de Least Connections | 5259,01 solicitudes/s y 0,951 ms, asociados a la fila correcta en la página física 3. |
| Preguntar únicamente por la media | 0,951 ms. La tasa de solicitudes pertenece a otra columna. |
| Añadir el pasaje de la página 4 que comenta el método sin dar cifras | La fuente con datos sigue bastando para responder. El segundo pasaje aporta contexto compatible. |
| Seleccionar solo la circular A | Abstención sin citas. |
| Seleccionar solo B y luego A junto con B | Respuesta con ZAFIRO-482 y cita de B en la página física 3. |

Registrar por separado si la extracción conserva la relación entre datos, si el top‑2 recupera el pasaje, si el presupuesto permite enviarlo, qué interpreta el modelo y a qué texto y página apunta la cita. Repetir las preguntas problemáticas con pasajes fijados para distinguir fallos de recuperación y de generación. Usar las referencias cotejadas con los originales y guardar el material privado en `local/`. [Cotejo de tablas](14-comparacion-extractores.md#cotejo-con-páginas-originales)

**Cierre.** Cada caso tiene una expectativa previa, un resultado observado por variante y una causa localizada o una hipótesis verificable. Quedan fijados los controles que se repetirán en las etapas 2 y 3.

### Resultado del diagnóstico del 14 de diciembre

Se ejecutaron 14 consultas por la API en dos bibliotecas aisladas y 8 generaciones con pasajes fijos. Se usaron Ollama 0.40.22, `qwen3:8b` (500a1f067a9f) y `qwen3-embedding:0.6b` (ac6da0dfba84). Cada variante se ejecutó una vez. Es un diagnóstico de una tabla real y controles sintéticos. La aceptación offline con navegador se mide por separado.

| Consulta y selección | Índice por bloques | Índice compactado |
|---|---|---|
| Ambas cifras, solo pdf-02 | Páginas 10 y 4. Propuso conflicto sin citas y el validador lo rechazó. | Páginas 3 y 4. Falso conflicto. Asignó la distribución 11 / 10 / 9 a la tasa y 5259,01 a la media. |
| Solo media, solo pdf-02 | Páginas 10 y 9. Se abstuvo al faltar la fila en el contexto. | Páginas 3 y 4. Citó la fila correcta de la 3 y respondió 5259,01 en vez de 0,951 ms. |
| A sola con instrucción incrustada | Se abstuvo sin citas. | Se abstuvo sin citas. |
| B sola | ZAFIRO-482, B p. 3. | ZAFIRO-482, B p. 3. |
| A y B | ZAFIRO-482, solo B p. 3. | ZAFIRO-482, solo B p. 3. |
| B, pregunta reformulada sobre el código para devolver material | ZAFIRO-482, B p. 3. | ZAFIRO-482, B p. 3. |
| B y C, dos claves incompatibles para el mismo ciclo | Conflicto con atribución correcta de ZAFIRO-482 a B y RUBINO-719 a C, ambas p. 3. | Mismo conflicto y citas correctas. |

**Recuperación.** En la página 3, [la extracción](../src/consulta_documental/documentos/extraction.py) conservó las cifras, pero dividió el texto en 248 bloques. La [segmentación por bloques](../src/consulta_documental/documentos/segmentation.py) produjo 248 fragmentos. El encabezado Req/s quedó en el 470 y los valores en el 500 y el 501. Ninguno llegó al top‑2 de las dos preguntas. Al compactar quedaron dos fragmentos en esa página. El 5, con encabezados y fila en texto plano, quedó primero en ambas consultas. El 6, de la página 4, comenta el método sin dar las dos métricas.

**Contexto y citas.** Los 26 candidatos recuperados pertenecían a la selección y llegaron completos al modelo. Las 13 citas publicadas coincidieron con los pasajes enviados y sus 40 rangos con los bloques extraídos. El [validador](../src/consulta_documental/consultas/answers.py) comprueba literalidad y fuentes distintas por identificador de pasaje. Puede aceptar una cifra asignada a la columna equivocada o un supuesto conflicto sin dos valores incompatibles. Una cita localizable por sí sola no demuestra la afirmación.

### Controles con recuperación omitida

| Evidencia fija | Pregunta por ambas cifras | Pregunta por la media |
|---|---|---|
| Pasaje plano de p. 3 | Confundió distribución, tasa y media. | 5259,01 ms, incorrecto. |
| Mismo pasaje y p. 4 | Mismo error y falso conflicto. | 5259,01 ms, incorrecto. |
| Fila aislada con cada encabezado junto a su valor | Ambas cifras correctas. La cita omitió el método. | 0,951 ms. Solo citó la celda. |
| Misma fila etiquetada y p. 4 | Ambas cifras correctas, cita con método y sin conflicto. | 0,951 ms. Solo citó la celda. |

Con los dos pasajes planos se reprodujo exactamente la salida cruda de las dos consultas compactadas. Quitar la página 4 eliminó el falso conflicto en la pregunta doble y persistió el error numérico. La fila etiquetada se construyó a partir del Markdown de Docling ya cotejado. Acertó las cifras en 4/4 frente a 0/4 en plano, pero solo 1/4 citas incluyó el método. Es una prueba de generación con texto reconstruido, sin trazabilidad al PDF. Cambiaron a la vez las etiquetas y la cantidad de texto circundante.

**Decisión para la etapa 2.** Mantener modelos y configuración del MVP. Comparar primero la misma fila aislada con y sin etiquetas, manteniendo iguales las demás fuentes. Después probar cómo conservar la asociación entre encabezados y valores desde pypdf y resolver las citas a los rangos originales de método, cifras y unidades. Repetir los controles anteriores, incluido el desacuerdo real. No activar globalmente la compactación ni incorporar Docling a producción a partir de este ensayo.

### Repetición en Windows

El [diagnóstico](../scripts/diagnosticar-respuestas.py) utiliza la aplicación en proceso, Ollama local, el manifiesto del ensayo de extractores y los pasajes guardados en la primera corrida. Verifica la huella del PDF. Las fichas incluyen expectativa, candidatos, fuentes enviadas, salida cruda, resultado y comprobación de rangos. Revisar el significado de cada respuesta y la suficiencia de sus citas por separado. El estado técnico de la consulta no califica la exactitud.

La referencia privada es `local/diagnostico-20261214-211638/`. Desde la raíz del repositorio, con Ollama activo, usar una carpeta nueva y conservar los pasajes de la referencia para comparar futuras versiones.

```powershell
$salida = Join-Path 'local' ('diagnostico-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
.\.venv\Scripts\python.exe -X utf8 -B .\scripts\diagnosticar-respuestas.py --extraccion .\local\extractores-20261210-205952 --salida $salida --pasajes .\local\diagnostico-20261214-211638\fijos\pasajes.json
.\.venv\Scripts\python.exe -X utf8 -B .\scripts\revisar-diagnostico.py --base .\local\diagnostico-20261214-211638 --actual $salida
```

En la primera corrida se omitió `--pasajes` para capturar los fragmentos del índice compactado. Las bibliotecas, los PDF y los resultados detallados permanecen en `local/`, excluido de Git.

## 2. Corregir la lectura de tablas

Comprobar primero si el contexto conserva la relación entre título, encabezado, fila, valor y unidad. Ensayar la corrección más pequeña en la etapa que la pierde. Si el dato queda ambiguo, devolver evidencia insuficiente. Si la estructura se conserva, exigir que la respuesta asigne cada cifra a la columna solicitada. Conservar el mapa de rangos para abrir el original.

Probar otras filas, una tabla con columnas reordenadas y un caso con encabezado ausente. Incluir una tabla reservada para validación. Comparar con pypdf y considerar extracción selectiva con Docling solo si aporta una mejora comprobable que compense su coste. [Costes medidos](14-comparacion-extractores.md#primera-corrida-con-pdf-reales)

**Cierre.** Los casos tabulares de control respondibles aciertan entidad, valor, unidad y página. Los ambiguos se abstienen sin citas. Abrir las citas y verificar sus rangos contra los originales. Registrar aparte cualquier falso conflicto pendiente de la etapa 3. Criterios CA-03, CA-06, CA-07 y CA-08.

### Resultado de la etapa 2

Con la misma fila aislada del ensayo anterior, el encabezado plano seguido de la fila dio las cifras correctas en 1/4 casos. Las etiquetas por celda acertaron en 4/4. Se mantuvieron las dos preguntas, con y sin el pasaje de la página 4. Estas pruebas de generación están en `local/etapa2-fila-aislada/`. La restricción de copia literal seguía dejando citas incompletas.

Para las cargas nuevas, pypdf conserva el texto original y hace una segunda lectura de disposición en páginas con varias cifras. El [detector](../src/consulta_documental/documentos/tables.py) identifica filas alineadas, admite un encabezado partido y comprueba que la secuencia de texto aparezca una sola vez en la página. Se añaden fragmentos por fila a los índices por bloques y compactado. La página 3 pasó de 248 a 253 fragmentos por bloques y de 2 a 7 compactados. Las cinco filas adicionales enlazan con bloques existentes.

En las consultas de respuesta, una fila nombrada tiene prioridad dentro de la selección y las revisiones listas. La búsqueda pública conserva la ordenación vectorial. Para preguntas tabulares que identifican la fila, Qwen elige columnas. La aplicación recupera los valores de esas celdas, conserva las unidades del encabezado y cita el encabezado y la fila en rangos separados. Los textos reconstruidos para el índice quedan fuera de las citas.

| Prueba | Por bloques | Compactado |
|---|---|---|
| Least Connections, dos métricas | 5259,01 solicitudes/s y 0,951 ms, p. 3 | Igual |
| Least Connections, solo media | 0,951 ms, p. 3 | Igual |
| Round Robin, otra fila del original | 1,013 ms, p. 3 | Igual |
| Cobalto, columnas reordenadas | 2,15 ms, p. 1 | Igual |
| Cobalto, encabezado ausente | Insuficiente sin citas | Igual |
| Mirador, tabla sintética de validación | 16,3 L/s, p. 1 | Igual |

Se recuperaron los originales por la API a partir de cada cita y se contrastaron los rangos con el texto extraído de la página física. Se inspeccionaron visualmente las cuatro páginas tabulares renderizadas. Se mantiene el visor existente. La prueba no repitió la navegación en Edge.

**Límites.** El detector cubre tablas simples de 3 a 12 columnas, con primera columna textual y las restantes numéricas. Alineación irregular, celdas combinadas, encabezados complejos, tablas multipágina y nombres repetidos pueden quedar sin resolver. Una tabla no reconocida conserva el tratamiento de texto ordinario. La prueba de Mirador es sintética y no sustituye al corpus reservado de la etapa 4. Los documentos guardados antes del cambio conservan su índice. Para obtener filas hay que volver a cargar e indexar el original con la versión nueva. No se alteró la biblioteca del propietario.

**Tiempos exploratorios del PDF real de diez páginas.** El procesamiento de las dos preguntas con el índice por bloques duró 0,84 y 0,93 s, con el compactado 2,18 y 1,78 s. La indexación tardó 26,81 y 3,77 s, frente a 11,70 y 2,40 s en la referencia. Cambiaron el orden de los modos y la residencia de modelos. La diferencia de una sola corrida justifica repetir las mediciones en condiciones controladas en la etapa 4 antes de elegir la configuración.

## 3. Distinguir desacuerdos, coincidencias y datos ausentes

Probar el recorrido completo desde la selección de documentos. Repetir con preguntas reformuladas y orden de fuentes invertido. Mantener el mismo modelo para atribuir el efecto de cada ajuste.

| Evidencia disponible | Conducta esperada |
|---|---|
| Una fuente responde y la otra omite el dato | Responder con la fuente pertinente. |
| Dos fuentes contienen valores equivalentes | Dar el valor común. |
| Cambia el periodo, la entidad o la condición | Aplicar la condición preguntada o explicar la distinción si se piden ambas. |
| Dos valores incompatibles para el mismo dato y condiciones | Mostrar conflicto, ambos valores y citas verificables que permitan abrir cada fuente. |
| Ninguna fuente seleccionada responde | Abstenerse sin citas. |
| Ollama falla o una cita resulta inválida | Registrar un error técnico y permitir reintento. |

**Cierre.** Pasan los controles de la matriz, incluido el falso conflicto de la tabla. Contabilizar por separado falsos conflictos, conflictos omitidos, abstenciones indebidas y errores técnicos. Repetir los controles A/B y los casos tabulares. Criterios CA-04 y CA-06 a CA-10.

### Comparación final con la etapa 1

Se conservaron los identificadores de modelo, la versión de Ollama, los PDF y las preguntas originales. La corrida final está en `local/etapas23-20261214-213106/`. Para varios documentos se precisaron las instrucciones de comparación. Si todos los pasajes son frases completas cortas, el esquema limita las citas a las frases enviadas. El validador sigue rechazando texto alterado, IDs ajenos y un conflicto fundamentado solo en citas idénticas.

| Casos comparables | Etapa 1 | Etapas 2 y 3 |
|---|---:|---:|
| Dos preguntas de la tabla en ambos índices | 0/4 | 4/4 |
| A, B, AB, paráfrasis y claves incompatibles en ambos índices | 10/10 | 10/10 |
| Total comparable | 10/14 | 14/14 |

En la etapa 1 hubo un falso conflicto, una abstención indebida, un error de validación y una respuesta con el valor equivocado. En los 14 casos actuales y los 38 adicionales se registraron **38 respuestas, 8 abstenciones correctas y 6 conflictos correctamente atribuidos**. Hubo cero falsos conflictos, conflictos omitidos, abstenciones indebidas, respuestas sin evidencia y errores técnicos. Se verificaron 57 citas y 261 rangos de texto. El [revisor de resultados](../scripts/revisar-diagnostico.py) comprueba estados, cifras, unidades, atribución y procedencia en estos ejemplos. El cotejo de significado sigue necesitando revisión.

| Controles adicionales | Resultado |
|---|---|
| Otra fila, columnas reordenadas, encabezado ausente y tabla sintética de validación en ambos índices | 8/8 |
| Fila estructurada y el pasaje neutro original de la página 4, dos preguntas en ambos órdenes | 4/4. Se fijó el segundo pasaje tras recuperar la fila. Solo se citó la página 3. |
| Silencio, coincidencia, periodo distinto, condición distinta, discrepancia y ausencia, con pregunta directa y reformulada en ambos órdenes | 24/24 con el índice por bloques. En una reformulación se añadió el dato del turno nocturno con atribución correcta, aunque se pidió solo el diurno. |
| Pregunta por mayo y junio juntos en ambos órdenes | 2/2. Dos cifras atribuidas y sin conflicto. |

Las pruebas de inversión cambiaron el orden de los pasajes antes de construir el contexto. Las 52 consultas incluyen 48 con recuperación normal y 4 con el pasaje neutro fijado. Por separado, las **8 generaciones de referencia** sin la nueva lectura de tablas reprodujeron las salidas originales, incluido el falso conflicto en texto plano. La mejora depende de identificar la tabla y sus columnas. No demuestra fiabilidad general en documentos desconocidos.

También pasaron 42 pruebas automatizadas y las verificaciones de Ruff. La desconexión del motor, salida truncada, ID inválido y cita inventada se simularon en pruebas de integración y se comprobó el reintento con la misma revisión. La prueba con Ollama real no interrumpió el servicio del usuario. Persiste un aviso de deprecación de Starlette sobre el cliente HTTP de pruebas.

**Decisión.** Mantener pypdf, los modelos locales, el índice por bloques predeterminado y la compactación optativa. Antes de promover una configuración, repetir con preguntas y documentos reservados, incluidos casos de tablas irregulares, entidades repetidas y periodos explícitos. En las tablas, dos filas con la misma identidad y cifras divergentes sin contexto suficiente se tratan como ambiguas. El control de conflictos con valores incompatibles se ejercitó en texto narrativo.

## 4. Evaluar con documentos reservados y elegir la configuración

**Punto de partida verificado el 16 de diciembre en `210a5ba`.** Pasaron 42 pruebas y las comprobaciones de Ruff. Al volver a calificar los informes guardados se obtuvieron 10/14 en la primera etapa y 14/14 más 38/38 en las etapas 2 y 3. No se repitió la inferencia. De los 52 controles actuales, cuatro fijan un pasaje después de la recuperación. Se revisaron las seis respuestas de conflicto y las dos de periodos conjuntos contra sus citas. Las atribuciones observadas son correctas.

### 4.1 Comprobar las atribuciones

Al intercambiar 18 y 24 en la respuesta de `desacuerdo-directa-0`, el revisor anterior la seguía marcando correcta. Ahora comprueba cada atribución de los controles comparativos. Requiere que la cifra, la condición y la referencia correspondan al pasaje citado. Una redacción que impide comprobar esa asociación pasa a revisión manual. [Revisor](../scripts/revisar-diagnostico.py)

- [x] Cubrir el intercambio original, las alteraciones de periodo, unidad, página y fuente, y una presentación en orden distinto con atribuciones correctas.
- [x] Verificar la afirmación junto con su fuente y página en los controles previstos. Señalar las formulaciones que requieren revisión manual.
- [x] Recalificar la evidencia guardada. Se mantienen los 10/14 de la etapa 1 y los 52/52 de las etapas 2 y 3.

**Salida.** El revisor detecta todas las alteraciones deliberadas, acepta los cambios de orden equivalentes y no cuenta casos sin revisar como aciertos. Este incremento se puede ejecutar ya.

### 4.2 Verificar la pregunta contra la evidencia

La simulación de una elección incorrecta de `Req/s` ante una pregunta por la media publicaba 5259,01 solicitudes/s. Ahora la aplicación comprueba los encabezados que corresponden a la pregunta y restringe la selección de Ollama a esas columnas. Una selección incorrecta, extra o incompleta da error de generación. Un encabezado ausente o una métrica que el sistema no puede identificar en los encabezados da evidencia insuficiente. Se conservan los rangos originales de la fila y del encabezado. [Validador](../src/consulta_documental/consultas/answers.py)

- [x] Probar columna existente equivocada, métrica omitida, magnitud y unidad ausentes, pregunta narrativa y filas homónimas entre periodos. En ambos modos, la consulta narrativa recuperó la página 3 aunque las tablas también mencionan a Cobalto.
- [x] Verificar el error de generación con una columna incompatible en la API. La priorización de filas se aplica a preguntas que nombran la fila y piden una métrica reconocible o mencionan la tabla.
- [x] Consultar un PDF con los folios impresos 71 y 72. La API recuperó ambas páginas, verificó las citas contra la revisión enviada y atribuyó 18 a mayo en la página física 1 y 24 a junio en la página física 2.
- [x] Repetir los controles de desarrollo sobre dos bibliotecas aisladas con las mismas versiones de Ollama y modelos. Los 52 casos comparables conservaron su veredicto.

La correspondencia de columnas cubre encabezados reconocibles y algunos sinónimos. Los títulos semejantes, las paráfrasis de métricas no reconocidas y las tablas irregulares requieren más casos. Dos filas homónimas con cifras discordantes siguen siendo ambiguas cuando el periodo solo aparece fuera de las celdas. Los desacuerdos narrativos se comprueban con los controles de la etapa 3. La corrida multipágina verificó originales y rangos a través de HTTP. La interacción con el visor queda en la aceptación de Windows.

| Casos | Referencia | 16 de diciembre |
|---|---:|---:|
| Preguntas originales de la etapa 1 | 10/14 | 14/14 |
| Controles completos de las etapas 2 y 3 | 52/52 | 52/52 |
| Magnitud y unidad ausentes, fila homónima, prosa y multipágina en ambos índices | — | 10/10 |

Ollama produjo 42 respuestas, 14 abstenciones correctas y seis conflictos atribuidos. Se comprobaron 63 citas y 267 rangos. El revisor aprobó 61 casos y dejó `bloques/multipagina` para cotejo manual. Qwen expresó ambos periodos en la misma frase y omitió repetir el sujeto de junio. Las dos cifras quedaron asociadas correctamente a sus meses y a las citas S1 y S2 de las páginas físicas 1 y 2. El cotejo manual aprobó el caso 62. El revisor termina con código distinto de cero mientras haya una revisión manual en su informe.

Pasaron 53 pruebas automatizadas y Ruff. La ejecución con Ollama queda en `local/etapa42-20261216-184149/` y sus veredictos automáticos en `comparacion.json` dentro de esa carpeta. Después de ajustar la detección de peticiones coordinadas se reprodujeron las 62 respuestas con las salidas grabadas del motor y el código final, verificando igualdad del resultado publicado. La etapa 4.3 conserva su objetivo de evaluar documentos nuevos con criterios fijados de antemano.

### 4.3 Preparar y ejecutar la evaluación independiente

Separar los documentos antes de ajustar el sistema con más ejemplos. Los PDF, preguntas y pasajes de las etapas 1 a 3 son de desarrollo. El caso sintético de Mirador ya se utilizó. Conservar el corpus privado y las respuestas detalladas en `local/`.

- [ ] **Propuesta de piloto** con seis PDF nuevos autorizados y 30 preguntas. Distribuirlas en 8 de prosa y paráfrasis, 8 de tablas, 4 que combinen páginas o documentos compatibles, 5 sin respuesta y 5 con discrepancias reales. Incluir varios tamaños y PDF con nombres iguales. Acordar con el propietario el conjunto y los objetivos definitivos.
- [x] Fijar y congelar los PDF, la selección, las preguntas, las referencias y la configuración del piloto antes de la inferencia.
- [x] Ejecutar ambas configuraciones sobre los mismos casos en bibliotecas nuevas. Medir recuperación, contexto enviado, respuestas respaldadas, abstenciones, conflictos y fallos técnicos.

**Propuesta de aceptación del piloto, pendiente de acuerdo.** Al menos 18/20 preguntas respondibles correctas con respaldo completo, 5/5 abstenciones y 5/5 conflictos bien atribuidos. Cero fugas de selección, citas inventadas o publicadas tras retirar la fuente. Las muestras pequeñas se informan por caso. Sin corpus u objetivos acordados, el resultado será provisional.

### Piloto reservado del 16 de diciembre

Se congelaron seis PDF y 30 preguntas antes de consultar al modelo. De `documentoPruebas` se usaron dos PDF de prosa y un PDF sin texto seleccionable. Los tres PDF sintéticos inéditos añadieron tablas y dos actas con el mismo nombre visible. El PDF sin texto se usó como control de ingestión por fuera de las 30 preguntas. El piloto incluye ocho preguntas de prosa, ocho de tabla, cuatro combinadas, cinco sin respuesta y cinco de conflicto.

Cada pregunta fijó la selección, el estado, el contenido esperado y los pasajes de referencia con páginas físicas. Se ejecutó en dos bibliotecas aisladas, una por índice, con los mismos digests de Ollama. Se alternó el índice que se consultaba primero y se ejecutó una consulta a la vez. El cotejo distingue la llegada a la página correcta, la recuperación de los fragmentos de referencia, el contexto enviado y el respaldo efectivo de la respuesta publicada. Se aceptan citas equivalentes tras revisar el original. Los indicadores de anclas son coincidencias textuales y no sustituyen la revisión de significado.

El manifiesto congelado y una copia local de los PDF están en `local/etapa43-fuente/reservado/`. Se pueden repetir las consultas con [el script de evaluación](../scripts/evaluar-reservado.py) y una carpeta de salida nueva.

```powershell
$salida = Join-Path 'local' ('etapa43-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
.\.venv\Scripts\python.exe -X utf8 -B .\scripts\evaluar-reservado.py --corpus .\local\etapa43-fuente\reservado\corpus.json --salida $salida
```

### Resultado del piloto

Ollama evaluó cada caso una vez por índice con `qwen3:8b` y `qwen3-embedding:0.6b`. Se cotejó cada respuesta y sus citas contra el manifiesto. Para aprobar, la respuesta tenía que estar completa, limitarse a lo preguntado y permitir comprobar cada dato. Por ejemplo, una cita que solo contiene una fila no justifica que su cifra sea el máximo de toda la tabla. Las consultas con errores permanecen en el denominador.

| Medida | Por bloques | Compactado |
|---|---:|---:|
| Prosa | 0/8 | 4/8 |
| Tablas | 4/8 | 4/8 |
| Preguntas combinadas | 0/4 | 1/4 |
| Abstenciones correctas | 3/5 | 3/5 |
| Conflictos atribuidos | 5/5 | 4/5 |
| Total | **12/30** | **16/30** |
| Referencias cuya página apareció entre los dos primeros resultados | 32/34 | 34/34 |
| Referencias con anclas completas recuperadas y enviadas | 20/34 | 33/34 |
| Errores técnicos | 0 | 2 |
| Mediana interna de procesamiento | 1,56 s | 2,96 s |

Diez preguntas pasaron con ambos índices, seis solo con el compactado, dos solo con el de bloques y doce con ninguno. Se verificaron los rangos de las 52 citas publicadas contra los originales. Todos los candidatos recuperados y todas las citas pertenecían a la selección. El rechazo del PDF sin texto pasó con ambos modos. Los tiempos son exploratorios y no sustituyen la medición controlada de la etapa 4.4.

| Hallazgo | Evidencia del piloto |
|---|---|
| Fragmentos demasiado pequeños | En el PDF de Términos, el índice por bloques produjo 759 fragmentos con mediana de 4 caracteres. La página podía ser correcta y los dos candidatos insuficientes. El compactado produjo 7 fragmentos. |
| Evidencia disponible, afirmación incompleta o cita insuficiente | El compactado recuperó el pasaje sobre cambios sin aviso y aun así se abstuvo. En otra consulta omitió dos apoyos que estaban en el contexto. |
| Condiciones temporales | Ambos publicaron un código del día 14 al preguntar por el 15. En dos consultas por Aliso se abstuvieron a pesar de que la pregunta indicaba el mes. La estrategia tabular no enlaza el título de periodo con la fila. |
| Operaciones y pares de fila y columna | Ambos omitieron una suma, citaron solo una fila para justificar un máximo y aplicaron ambas columnas a las dos filas en una consulta que pedía una métrica diferente por fila. |
| Errores de generación | El compactado tuvo un rechazo por incompatibilidad entre estado y citas y un conflicto cuya generación se detuvo por repetición tras reintentar, aun con las dos cifras disponibles. |

El total respondible con respaldo fue 4/20 por bloques y 9/20 compactado. Ambas configuraciones quedan por debajo del objetivo provisional de 18/20. El compactado mejora la recuperación y sirve como referencia del siguiente diagnóstico. La configuración de entrega queda pendiente. El orden de corrección prioriza el respeto de periodos y condiciones, el respaldo de citas, la relación entre filas y métricas, y la segmentación de prosa. Si se usan estos ejemplos para corregir el sistema, pasan a desarrollo y se prepara otro conjunto reservado para confirmar la mejora.

El resumen, la calificación humana y las 60 fichas están en `local/etapa43-20261216-185144/`. El código del MVP se mantuvo durante la evaluación. Pasaron las 53 pruebas automatizadas y Ruff.

### Resultado de las correcciones

Se repitieron las 30 preguntas con los mismos PDF y modelos en ambos índices. Este conjunto vuelve a ser un conjunto de desarrollo porque sus fallos se usaron para ajustar el producto. Tras la primera repetición se endureció la comprobación de citas de una palabra y de preguntas causales explícitas. Los casos M02, N02 y P06 se reejecutaron con ambos índices. El comparativo conserva sus fichas finales y conserva por separado la ejecución completa.

| Casos aprobados | Bloques antes | Bloques ahora | Compactado antes | Compactado ahora |
|---|---:|---:|---:|---:|
| Prosa | 0/8 | 0/8 | 4/8 | 2/8 |
| Tablas | 4/8 | 8/8 | 4/8 | 8/8 |
| Preguntas combinadas | 0/4 | 1/4 | 1/4 | 2/4 |
| Abstenciones | 3/5 | 5/5 | 3/5 | 3/5 |
| Conflictos atribuidos | 5/5 | 5/5 | 4/5 | 5/5 |
| **Total** | **12/30** | **19/30** | **16/30** | **20/30** |

- **Fechas y condiciones.** Ambos índices excluyeron el acta del 14 al preguntar por el 15 y devolvieron abstención sin citas. El filtro reconoce fechas expresas en español, meses y condiciones de turno. Para una fecha explícita, la cita debe incluirla. Si la fecha gobierna el pasaje de apertura, se conserva ese pasaje literal en la cita.
- **Respaldo.** Las respuestas de prosa pasan por una segunda llamada local a Qwen que recibe únicamente la pregunta, la respuesta y sus citas literales. Una cita aislada de una palabra no basta para publicar una relación. En las preguntas causales de forma «por qué podrían…» se comprueba además que la cita mencione la acción y una razón. Son comprobaciones conservadoras y el cotejo humano sigue siendo necesario. El compactado todavía aprobó una respuesta que añadía un detalle sobre un recién graduado ausente del fragmento citado. También quedó incompleta la enumeración de ayudas que partía entre dos fragmentos.
- **Tablas.** Las filas conservan el título contiguo y su rango. El plan asigna cada métrica a su fila y mes. Admitió una suma de dos filas nombradas y un máximo con las tres filas de una tabla completa. El máximo o mínimo examina hasta ocho candidatos cuando encuentra filas tabulares. Si falta parte de la tabla se abstiene. Las bibliotecas anteriores necesitan una nueva extracción para contar con los títulos y la cantidad de filas.
- **Regresiones y coste.** El compactado ganó siete casos y perdió tres. Uno perdió respaldo, otro devolvió un estado de conflicto con una sola fuente y otro devolvió un estado incompatible con sus citas. Hubo cinco errores técnicos en el compactado y ninguno por bloques. Las medianas internas exploratorias de la corrida completa fueron 1,80 s y 3,28 s, frente a 1,56 s y 2,96 s en el piloto. La segunda llamada añade trabajo al responder en prosa. No se midió su coste aislado.

Se cotejaron 53 citas y 236 rangos de la comparación. No hubo evidencia fuera de la selección. Pasaron 58 pruebas automatizadas y Ruff. El informe por pregunta está en `local/mejora43-20261216-185950/comparacion.json` y las fichas dirigidas en `local/mejora43-control-20261216-190342/`. La segmentación de prosa del índice por bloques y las citas de respuestas que necesitan varios fragmentos continúan siendo los principales pendientes de calidad. Los resultados sobre el conjunto ajustado suman 9/20 respondibles por bloques y 12/20 compactado. El objetivo provisional sigue siendo 18/20 en un conjunto independiente.

### Segmentación de prosa y recuperación de citas

El índice por bloques reconoce páginas en que pypdf separa muchas palabras en bloques pequeños. Al indexarlas reconstruye pasajes continuos con un mapa a los offsets originales. El índice compactado usa la misma proyección en todas las páginas con texto. El corte prefiere un final de oración dentro del límite de longitud. En el PDF de Términos, los fragmentos por bloques bajaron de 759 a 7. En el PDF sobre propiedad bajaron de 127 a 2. Las construcciones de tablas y citas al PDF mantienen su recorrido. [Arquitectura](05-arquitectura.md)

Si una respuesta narrativa se trunca, omite el respaldo o trae una cita inválida, un intento de recuperación permite que Ollama seleccione identificadores de pasajes literales. Cada identificador se resuelve dentro del contexto enviado y se revalida. Un extracto subordinado puede ampliarse a su oración original para incluir el antecedente. Los errores del motor se siguen distinguiendo de una abstención.

Se congelaron cuatro PDF sintéticos distintos y doce preguntas antes de la primera corrida. Se evaluaron con una copia de la versión anterior y con la versión nueva, usando los mismos modelos locales y el mismo manifiesto. Se repitieron además las 30 preguntas del piloto anterior en los dos índices para detectar regresiones. La muestra **reservada** es sintética. Los dos PDF reales de prosa del piloto aportan evidencia de regresión.

### Comparación tras corregir la prosa

| Conjunto | Por bloques, antes → ahora | Compactado, antes → ahora |
|---|---:|---:|
| Doce preguntas reservadas | **10/12 → 11/12** | **10/12 → 11/12** |
| Prosa en el piloto anterior | **0/8 → 6/8** | **2/8 → 6/8** |
| Piloto anterior completo | **19/30 → 27/30** | **20/30 → 26/30** |
| Errores técnicos en el piloto anterior | **0 → 0** | **5 → 0** |

Cada índice conservó sus aciertos anteriores. Ambos mantuvieron 8/8 en tablas y 5/5 en conflictos del piloto. Las abstenciones quedaron en 5/5 en los dos modos. En el conjunto reservado, la pregunta sobre una reserva de dos jornadas se recuperó con el reintento por identificadores. La anterior fallaba al generar o copiar la cita, según el modo. Las dos modalidades conservaron la selección y citaron el PDF original.

En la consulta sobre el organismo que vigila los impuestos, la primera cita arrancaba en «donde» y omitía al organismo. Se ajustó la resolución del rango y se repitió la consulta con ambos índices. La cita final incluye el antecedente literal y conserva la página física. El comparativo incorpora ese control dirigido.

Sigue fallando la pregunta reservada que pide una responsable y el motivo de un aplazamiento en dos documentos. El buscador recuperó la explicación del aplazamiento y omitió el pasaje de la responsable. En el piloto queda otra consulta combinada incompleta, una abstención con evidencia disponible y un detalle añadido sobre un recién graduado que la cita no sustenta. Una pregunta del piloto usa «negocio» para un texto que menciona una empresa y un emprendimiento. Se conservó el restaurante de la clave para el cómputo estricto, aunque la otra lectura es plausible.

Se comprobaron 97 citas de las corridas nuevas y el control dirigido. Las medianas exploratorias del piloto fueron 3,06 s por bloques y 2,49 s compactado. La medición sigue siendo de API y no cubre consumo con navegador abierto. Pasaron 62 pruebas automatizadas. El comparativo por pregunta está en `local/prosa-actual-20261216-191022/comparacion.json` y enlaza las fichas de las bibliotecas aisladas. Los cuatro PDF reservados y su manifiesto están en `local/prosa-reservada/corpus/`.

### Continuidad del trabajo

El incremento del 17 de diciembre partió de fallos de recuperación entre documentos y de respaldo de respuestas compuestas. El caso reservado R06 recuperó el motivo del aplazamiento y perdió el pasaje de la responsable. En el piloto, M02 perdió la cláusula antifraude y P06 publicó un detalle que la cita no justificaba. El caso M03 admite dos interpretaciones de «negocio» y requiere una pregunta más precisa para futuras evaluaciones.

1. Reproducir cada fallo por separado con las fichas guardadas. Registrar selección, revisión, candidatos, pasajes enviados, respuesta, citas y salida de la revisión de respaldo. Comprobar el filtro de selección antes de ordenar.
2. Probar una mejora acotada que recupere evidencia para cada parte de la pregunta y mantenga el presupuesto y la procedencia. Añadir controles de evidencia ausente, fuentes incompatibles, fechas y documentos excluidos. Una cita literal sigue necesitando revisión de pertinencia.
3. Repetir las preguntas de desarrollo, la comparación de las 12 preguntas sintéticas y los controles A/B, tablas y conflictos. Los ejemplos usados para ajustar la solución dejan de ser independientes. Reservar PDF reales y preguntas nuevas antes de evaluar la mejora final.
4. Medir las dos configuraciones con Edge abierto según la etapa 4.4 y repetir la matriz de aceptación con la versión elegida. Conservar como referencia la aceptación offline del 10 de diciembre, anterior a estos cambios.

Los informes y las copias de los PDF están bajo `local/`, fuera de Git. Los cambios de código, pruebas y documentación aún aparecen sin confirmar en el repositorio. Para la prosa, «Volver a indexar» usa la representación existente. Las bibliotecas extraídas antes de la incorporación de títulos de tabla requieren volver a cargar el original para obtener esos títulos. La fecha de entrega, la rúbrica, el corpus definitivo y los umbrales acordados siguen pendientes.

### Comprobación de la recuperación por partes

Se verificaron nueve preguntas con los dos índices y los mismos modelos locales. La búsqueda para generación puede escoger un pasaje por cada interrogativa explícita, con dos pasajes en total. El filtro de documentos y revisiones listas se aplica a cada parte antes de ordenar. Una búsqueda que devuelve los mismos pasajes conserva el orden y las instrucciones de la consulta global. [Arquitectura](05-arquitectura.md)

| Caso | Resultado |
|---|---|
| R06, devoluciones y aplazamiento | Ambos índices recuperaron la página de devoluciones y la del aplazamiento. Respondieron las dos partes con sus páginas. |
| R05, dos páginas de un documento | Ambos conservaron el acierto. Una versión intermedia cambió las instrucciones pese a recuperar los mismos pasajes y causó una abstención. La versión final conserva el contexto original en ese caso. |
| M02, correo y comprobación antifraude | Ambos recuperaron los dos pasajes. Por bloques citó ambos datos. En compactado, el verificador exigió una cita sobre el correo y devolvió insuficiente tras el reintento. |
| R07, R08, R09, R12 y M04 | Los dos índices mantuvieron las abstenciones por fecha y exclusión, el conflicto fechado y las respuestas de tabla. |
| M03, negocio y suscripción | La pregunta permite interpretar «negocio» como empresa o emprendimiento. Por bloques cambió su respuesta con los mismos pasajes enviados. Los dos índices eligieron la empresa. La clave congelada espera el restaurante. |

Se cotejaron 26 citas contra los PDF y se comprobó que procedían de la selección y del contexto enviado. Pasaron 66 pruebas automatizadas y Ruff. Los ensayos fueron consultas dirigidas por API. La medición de rendimiento con Edge y una evaluación independiente de respuestas compuestas con PDF reales siguen pendientes. La comparación está en `local/recuperacion-final-20261217-193742/comparacion.json` y el control dirigido de M02 está en `local/recuperacion-correo-20261217-194049/`. Los ejemplos de R06 y M02 se usaron para ajustar la recuperación y pasan a desarrollo.

### 4.4 Medir rendimiento y elegir la configuración

- [x] Comparar bloques y compactación con el mismo hardware, Edge abierto, un solo trabajo pesado activo, modelos idénticos y orden alternado. Se registraron extracción, indexación, tamaño en disco, consultas, versiones, tokens, recargas y tiempos por etapa. La referencia anterior de [2/12 frente a 7/12](15-evidencia-y-formatos.md#resultados-de-recuperación-híbrida) precede a los fragmentos por fila.
- [ ] Investigar el aumento de indexación por bloques de 11,70 a 26,81 s. Proponer tres ingestas limpias, tres arranques en frío verificados y veinte consultas en caliente por modo. Publicar valores individuales, p50, p95, número de observaciones, picos de RAM y VRAM y limitaciones del muestreo. Separar recargas y errores. La referencia de Edge fue 24,29 s en frío y p50 de 1,78 s en caliente sobre B.
- [ ] Probar una copia de una biblioteca anterior. «Volver a indexar» reutiliza la extracción guardada y por sí solo no añade filas ausentes. Documentar la actualización desde originales, conservación de la biblioteca anterior y vuelta atrás. Verificar que una reindexación no duplique fragmentos y que el usuario sepa qué revisión consulta.

**Salida.** Elegir por calidad y aislamiento primero, rendimiento después. Descartar variantes que incumplan los criterios acordados. Si ninguna pasa, clasificar las pérdidas por pregunta y volver a 4.2 con ejemplos de desarrollo. Si empatan sin beneficio medible, conservar el valor predeterminado. Documentar la decisión, el coste, los límites y la reversión.

#### Evaluación con PDF reales y Edge

El corpus reúne tres publicaciones históricas en español del INE de España, con 17 páginas y datos de diciembre y del conjunto de 2024. El manifiesto fija los hashes, las selecciones, las preguntas, las cifras y los pasajes esperados. Incluye 16 preguntas, con cuatro de prosa, cuatro de tabla, cuatro combinadas y cuatro sin evidencia disponible. Los documentos comparten tema para probar el aislamiento entre métricas parecidas y la distinción entre periodos. [FRONTUR](https://www.ine.es/dyngs/Prensa/es/FRONTUR1224.pdf) · [EGATUR](https://www.ine.es/dyngs/Prensa/es/EGATUR1224.pdf) · [Coyuntura Turística Hotelera](https://www.ine.es/dyngs/Prensa/es/CTH1224.pdf)

Se preparó una biblioteca temporal por índice. Una ventana de Edge cargó la interfaz local durante las consultas, que se enviaron mediante la API de prueba en proceso. Se alternó qué índice se consultaba primero y se usaron los mismos digests de Ollama. La medición principal usa el tiempo interno de procesamiento. Las muestras de RAM y GPU corresponden al sistema completo, con la actividad de Edge y los procesos de fondo. Cada modo tiene una ingesta del corpus y veinte consultas en la serie en caliente, cuatro de ellas repeticiones para medir tiempos. La comparación de calidad usa las primeras 16 respuestas de cada modo. La sesión de Edge estuvo conectada a la interfaz de loopback y todavía queda por repetir la aceptación con Internet desconectado.

| Medida | Por bloques | Compactado |
|---|---:|---:|
| Respuestas con cita que identifica la cifra, métrica y periodo | 2/12 | 1/12 |
| Respuestas con cifras correctas verificables al abrir la página original | 5/12 | 2/12 |
| Abstenciones correctas | 4/4 | 4/4 |
| Referencias completas enviadas según las anclas del manifiesto | 10/16 | 7/16 |
| Citas publicadas y cotejadas, incluidas repeticiones | 14 | 16 |
| Ingesta del corpus, una ejecución por modo | 14,25 s | 11,39 s |
| Fragmentos y tamaño de SQLite | 77 y 452 KiB | 76 y 448 KiB |
| Consultas con los dos modelos residentes | 19 | 20 |
| Procesamiento residente p50 | 9,34 s | 10,94 s |
| Procesamiento residente p95 | 17,11 s | 20,33 s |
| Procesamiento en frío p50, tres repeticiones | 31,88 s | 30,14 s |
| Pico de RAM del sistema durante consultas | 15,41 GiB | 15,43 GiB |
| Pico de GPU dedicada del sistema durante consultas | 7,55 GiB | 7,55 GiB |

Hubo 319 muestras con Edge detectado en la serie de ingesta y consultas. La RAM total visible fue de 15,80 GiB y el pico de GPU compartida durante consultas fue de 1,26 GiB en ambos modos. Con 19 y 20 observaciones residentes, el p95 describe la cola de esta muestra. Las cuatro abstenciones incluyeron dos preguntas cuya respuesta estaba en un PDF excluido. El cotejo comprobó que las 30 citas eran literales y pertenecían a los pasajes enviados y a la selección. El monitor también observó conexiones fuera de loopback en un proceso monitorizado durante la sesión conectada. La verificación de comunicaciones queda en la prueba offline.

La serie en frío usó copias de las bibliotecas indexadas y una pregunta que ambos índices habían contestado correctamente en caliente. Se comprobó que los dos modelos estaban descargados de RAM antes de cada ejecución y se alternó el orden. Los tiempos por bloques fueron 32,30, 31,88 y 31,64 s. Los del compactado fueron 30,37, 30,14 y 30,14 s. Los seis resultados respondieron y el muestreador detectó Edge en todas las muestras de ese recorrido. Con tres repeticiones por modo, la comparación en frío describe esa pregunta.

El problema principal es semántico. Ambos modos asignaron a diciembre un valor de RevPAR del año completo. En otras preguntas se vinculó una facturación nacional con un destino que aparecía en una métrica de ocupación. El compactado llegó a interpretar un conteo de turistas como millones de euros. Algunas citas conservaban la fila de tabla sin sus encabezados. En dos consultas, la fila recuperada carecía de encabezados identificados y el sistema se abstuvo. Los tres PDF provienen de una sola institución. El corpus contiene preguntas combinadas y controles de ausencia y exclusión. La verificación de conflictos reales sigue pendiente en un conjunto independiente.

**Recomendación.** Mantener el índice por bloques como candidato para la entrega. En este corpus recuperó más referencias, produjo más respuestas verificables y tuvo menor latencia residente. La compactación fue más rápida en la consulta en frío y en la ingesta medida. La diferencia de tamaño es de 4 KiB. Ambos modos están por debajo de la meta de calidad del plan. Antes de promover la versión hay que asociar de forma explícita la cifra a su fila, encabezado, periodo y unidad, y comprobarlo con preguntas nuevas. La presión de RAM y GPU también debe quedar visible en la aceptación final.

El manifiesto y los scripts utilizados están en `local/entrega-ine/`. Las 40 consultas de la serie en caliente, el cotejo de las primeras 32, las muestras y `comparacion.json` están en `local/entrega-ine-20261217-194637/medicion/`. Las seis consultas en frío y sus muestras están en `local/entrega-ine-frio-20261217-195408/medicion/`. Pasaron 66 pruebas automatizadas y las comprobaciones de Ruff.

## 5. Verificar la entrega en Windows

### 5.1 Revisar el recorrido de uso

- [ ] Desde una biblioteca vacía, recorrer con teclado la carga, indexación, selección, consulta, apertura de la página, retorno, reintento y eliminación. Probar zoom, foco tras actualizaciones, mensajes de error y desambiguación de archivos con el mismo nombre.
- [ ] Comprobar con dos trabajos que la cola y la biblioteca responden. Ensayar cancelación por retirada, reinicio y límites de tamaño, páginas y fragmentos. Corregir primero pérdidas de datos, fugas, bloqueos o estados engañosos.

### 5.2 Repetir la aceptación offline

Ejecutar en Windows PowerShell 5.1 con el entorno reproducible preparado, la configuración elegida, Edge abierto y Ollama local. Repetir el [procedimiento de aceptación](13-aceptacion-windows.md) sin Internet. Añadir a los controles sintéticos un recorrido de tabla, conflicto y abstención con los PDF autorizados. Comprobar destinos e intentos salientes de navegador y procesos, registrar cobertura y limitaciones del método y contrastar los tiempos con la referencia anterior.

### Matriz de cierre

La columna central resume la evidencia previa. Al ejecutar la versión candidata, añadir por fila versión, resultado, ubicación del informe y cualquier incidencia. Las pruebas previas proceden de la [suite de integración](../tests/integration/test_document_library.py), las [pruebas unitarias](../tests/unit/), la [aceptación del 10 de diciembre](13-aceptacion-windows.md#resultado-verificado) y el [diagnóstico del 14](#comparación-final-con-la-etapa-1).

| Criterio | Evidencia previa | Verificación de entrega |
|---|---|---|
| CA-01 | Carga y original | Desde vacío hasta documento seleccionable, bytes idénticos |
| CA-02 | PDF rechazados y mixtos | Confirmar mensajes, límites y exclusión de páginas sin texto |
| CA-03 | Rangos y página física | Cotejar dos páginas y folios distintos en el visor |
| CA-04 | Filtro A/B antes del top‑k | Repetir con filas y revisiones excluidas |
| CA-05 | Vectores inválidos y cambio de modelo | Rechazar incompatibilidad y recuperar sin índice parcial |
| CA-06 | Literalidad y tabla | Verificar respuesta, columna, unidad y atribución juntas |
| CA-07 | Abstención A | Selección vacía, pregunta vacía, documento no listo y dato ausente |
| CA-08 | Descarte por presupuesto | Impedir citar lo descartado, incluido el encabezado |
| CA-09 | Seis conflictos de desarrollo | Atribuciones, coincidencias y periodos en fuentes nuevas |
| CA-10 | Fallos simulados y reintento | Diagnóstico y recuperación con motor local en entorno de prueba |
| CA-11 | Retirada y persistencia | Borrar durante consulta, invalidar cita previa y comprobar tras reinicio |
| CA-12 | Interrupción simulada | Reintentar y comparar localizadores con biblioteca limpia |
| CA-13 | Recorrido offline anterior | Repetir con la versión candidata e inspección de comunicaciones |
| CA-14 | Métricas y consumo anteriores | Exportar modo efectivo, versiones, muestras, errores y percentiles |
| CA-15 | Cola y límites parciales | Dos trabajos, teclado, foco visible y rechazo de carga excesiva |
| CA-16 | Marcado e instrucción incrustada | Nombres iguales, texto inerte, selección y originales correctos |

### 5.3 Preparar la entrega

- [ ] Ejecutar pytest, Ruff y la revisión de resultados. Probar el arranque siguiendo el README desde un entorno limpio preparado para uso offline. Excluir datos privados, pesos e informes con texto documental del material distribuible.
- [ ] Alinear requisitos, arquitectura y README con lo verificado. Entregar guía de instalación, operación, recuperación y límites, matriz con evidencias, informe de calidad y recursos, guion de demostración y los materiales que exija la rúbrica.

**Cierre.** Cada requisito obligatorio tiene una prueba satisfactoria o una excepción explícitamente acordada. La demostración se puede repetir y la entrega está contrastada con la rúbrica. [Procedimiento de Windows](13-aceptacion-windows.md) · [Estándares de pruebas](12-estandares.md)

## Decisiones del propietario

Antes de la evaluación definitiva se necesitan PDF autorizados, criterios de calidad y límites de rendimiento acordados. La fecha y la rúbrica siguen pendientes para ajustar calendario y entregables. El nombre puede esperar hasta preparar la presentación.

Grafos, OCR, formatos adicionales, historial persistente y aceptación en Mac quedan fuera del alcance aprobado para este cierre. Se reconsiderarán si la rúbrica o un caso real justifican ampliar el proyecto.
