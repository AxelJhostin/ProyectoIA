# Plan de cierre del MVP en Windows

**14 de diciembre de 2026 · Etapas 1 a 3 verificadas en los controles de desarrollo · Sigue la etapa 4 de 5.** El recorrido offline de referencia pasó 10/10 comprobaciones y 7/7 consultas con dos PDF sintéticos. La meta de este plan es demostrar además que cada respuesta sobre documentos reales utiliza la evidencia correcta, conserva sus unidades y permite comprobarla en el original. [Aceptación de referencia](13-aceptacion-windows.md#resultado-verificado) · [Alcance y criterios](03-requerimientos-y-reglas.md)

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

Antes de ajustar con más ejemplos, separar documentos y preguntas de desarrollo de los que se reservarán para evaluación. Anotar selección, página física, pasaje aceptable, estado esperado, valor y unidad. Acordar con el propietario el corpus definitivo y los umbrales de calidad y rendimiento antes de la evaluación final.

Comparar bloques y compactación por página con búsqueda vectorial y contexto JSON. La referencia exploratoria fue 2/12 frente a 7/12 en recuperación top‑2. Medir además respuestas correctas con respaldo, errores por categoría, citas que abren el pasaje previsto, tiempos en frío y en caliente y picos de RAM y VRAM. Revisar las preguntas que mejoran y las que empeoran. [Resultados anteriores](15-evidencia-y-formatos.md#resultados-de-recuperación-híbrida)

**Cierre.** Documentar la decisión sobre la configuración predeterminada, sus límites y cómo reindexar y volver a la anterior. Exigir el cumplimiento de los umbrales acordados, los controles previos y la compatibilidad con bibliotecas existentes. Si falta el corpus definitivo, marcar la comparación como provisional.

## 5. Verificar la entrega en Windows

- Revisar los 16 escenarios de aceptación con una fila por criterio, evidencia, versión, resultado y cualquier pendiente. Comprobar específicamente los pasajes que cruzan páginas, la navegación por teclado, el foco, la cola y los límites de carga.
- Repetir la aceptación sin Internet con Edge y Ollama sobre la configuración de entrega. Incluir retirada durante una consulta, reintentos, reinicio, documentos con nombres iguales e instrucciones incrustadas. Contrastar las mediciones con la referencia del 10 de diciembre.
- Ejecutar las pruebas automatizadas y Ruff. Verificar las instrucciones de arranque desde el entorno bloqueado. Actualizar README, arquitectura, guía de demostración y resultados con las versiones probadas y los límites conocidos.

**Cierre.** Cada requisito obligatorio tiene una prueba satisfactoria o una excepción explícitamente acordada. La demostración se puede repetir y la entrega está contrastada con la rúbrica. [Procedimiento de Windows](13-aceptacion-windows.md) · [Estándares de pruebas](12-estandares.md)

## Decisiones del propietario

La fecha exacta y la rúbrica determinarán el calendario y los entregables académicos. El corpus y los umbrales definitivos se necesitan para cerrar la etapa 4. El nombre del producto sigue pendiente para la presentación. Las tres primeras etapas pueden comenzar con los archivos disponibles.

Grafos, OCR, formatos adicionales, historial persistente y aceptación en Mac quedan fuera del alcance aprobado para este cierre. Se reconsiderarán si la rúbrica o un caso real justifican ampliar el proyecto.
