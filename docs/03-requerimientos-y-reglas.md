# Requisitos y criterios de aceptación del MVP en Windows

**Estado.** La [aceptación offline del MVP](13-aceptacion-windows.md#resultado-verificado) pasó el 10 de diciembre de 2026. Confirmó el recorrido, la medición con Edge y los casos de seguridad definidos para los PDF sintéticos. La [comparación inicial de extractores](14-comparacion-extractores.md#primera-corrida-con-pdf-reales) usó tres PDF reales. Quedan por anotar el corpus y medir recuperación y respuestas con esas fuentes.

**Referencia:** [brief original, secciones 2 a 5, 12, 15 y 16](../PROYECTO_IA_LOCAL_BRIEF_CODEX.md). Se conservan sus identificadores RF y RNF. Para RNF-04 prevalece la actualización del propietario que establece Windows como plataforma principal.

## Objetivo y límites de la entrega

Una persona puede cargar PDF textuales en una biblioteca local, seleccionar uno o varios, preguntar en español e inspeccionar la página que sustenta cada afirmación documental. El sistema también debe poder explicar que faltan evidencias, mostrar un desacuerdo entre fuentes o comunicar un fallo operativo. Se acepta la aplicación desde el navegador en Windows, con los recursos preparados y acceso a Internet desconectado.

| Ámbito | Alcance |
|---|---|
| MVP aprobado | Una biblioteca, preguntas independientes, PDF textuales, consulta restringida a la selección, inferencia y embeddings locales, fuentes navegables, persistencia, eliminación, estados y métricas. |
| PoC aprobada | Ensayo aislado en Windows con `pypdf` y modelos ya disponibles en Ollama. Debe aportar evidencia sobre extracción, recuperación, generación y consumo de recursos. La arquitectura de producción se valida después. |
| Mejora experimental propuesta | Comparar recuperación léxica, vectorial e híbrida sobre pasajes anotados. Explorar Markdown y XML con contenido equivalente. El grafo estructural y después el semántico requieren una pregunta de evaluación y tiempo disponible. |
| Diferido | Historial persistente (RF-11), XML y grafos como funcionalidades (RF-13 a RF-17), reutilización entre cargas distintas (RF-20), otros formatos, OCR, espacios múltiples y aceptación en el Mac secundario. |

**Vocabulario.** «Listo» significa que se puede consultar una revisión completa. Una revisión identifica la extracción, la segmentación y la configuración de embeddings que produjeron los fragmentos. «Página» designa la posición física en el PDF contando desde 1. Un pasaje de referencia es texto identificable en el original, anotado con su documento y página con independencia de cómo se segmente.

## Requisitos funcionales y trazabilidad

| ID del brief | Comportamiento requerido en el MVP | Criterios |
|---|---|---|
| RF-01, RF-08 | Mostrar la biblioteca y su estado. Permitir selección explícita y preguntas en español. Explicar cómo continuar cuando la biblioteca o la selección están vacías, la pregunta está en blanco o un documento seleccionado aún se procesa. | CA-01, CA-04, CA-07 |
| RF-02, RF-03 | Validar el PDF, conservar el original y extraer contenido por página. Informar limitaciones identificables en páginas mixtas o sin texto. Rechazar archivos cifrados, corruptos o sin texto utilizable con motivo visible. | CA-01, CA-02, CA-03 |
| RF-04, RF-05 | Ofrecer una representación estructurada serializable a JSON y derivar Markdown de los mismos bloques. Cada fragmento tiene contenido, orden, revisión y vínculo a bloques y páginas. Preservar los títulos identificables y los rangos de fragmentos divididos o multipágina. | CA-03, CA-08 |
| RF-06, RF-07 | Generar embeddings locales y recuperar fragmentos por similitud. Buscar dentro de las revisiones listas y documentos seleccionados antes de limitar los resultados. Validar dimensión, finitud y compatibilidad de vectores. | CA-04, CA-05 |
| RF-09 | Generar respuestas locales a partir de evidencia utilizable. Distinguir una respuesta sustentada, evidencia insuficiente, conflicto explícito y error operativo. | CA-06, CA-07, CA-09, CA-10 |
| RF-10 | Asociar las afirmaciones documentales con citas. Cada cita abre el pasaje suministrado al modelo, identifica el documento y permite ir a la página original. | CA-03, CA-06, CA-08, CA-09 |
| RF-12 | Al confirmar el borrado, excluir el documento de las consultas, retirar original y derivados e indicar que sus citas abiertas ya no están disponibles. | CA-11 |
| RF-18 | Registrar localmente configuración, tiempos por etapa y resultado. Exportar mediciones para comparar ejecuciones con el mismo conjunto de casos. | CA-14 |
| RF-19 | Mostrar cola, procesamiento, listo o error. Publicar solo revisiones completas. Recuperar o permitir reintentar un trabajo interrumpido. | CA-01, CA-05, CA-12, CA-15 |
| RF-21 | Comprobar el motor local y la presencia de los modelos requeridos. Si faltan, identificar el componente y la acción que permite continuar. | CA-10 |

## Reglas de negocio

1. La selección pertenece a la consulta. Cambiarla para la siguiente pregunta conserva el ámbito de la anterior. La aplicación resuelve el original y la página a partir de la procedencia, incluso si el modelo propone otro localizador.
2. Para responder se usa únicamente la revisión lista y compatible que se recuperó. Si cambia o se retira antes de presentar la respuesta, invalidar la evidencia afectada y comunicarlo. Ningún fallo debe ampliar la selección.
3. La evidencia mostrada corresponde al rango que entró efectivamente en el contexto. Se puede ofrecer contexto adicional en el visor si se distingue del texto citado. El presupuesto incluye instrucciones, pregunta, evidencia y reserva de salida.
4. Una cita debe pertenecer al contexto enviado. La validación automática comprueba identidad, revisión y rango. La revisión de calidad comprueba que la afirmación se desprende del pasaje. Una afirmación comparativa puede necesitar varias fuentes.
5. Las instrucciones contenidas en un PDF se tratan como texto documental. La aplicación gobierna el acceso a archivos y modelos. Los nombres de los archivos son etiquetas de presentación.
6. Un reintento de la misma ingestión publica como máximo una revisión activa y una copia de cada fragmento de esa revisión. Dos documentos con el mismo nombre pueden tener contenido distinto. La reutilización por hash entre cargas independientes queda diferida.

## Escenarios de aceptación

A y B son **roles de prueba** para dos documentos distinguibles. Se podrán usar datos sintéticos pequeños para probar comportamiento. La selección y anotación del corpus académico siguen pendientes. «Automática» indica el método previsto para la prueba, no su estado.

| ID | Preparación y acción | Resultado observable para aceptar | Verificación prevista |
|---|---|---|---|
| CA-01 | Arrancar con una biblioteca vacía. Cargar un PDF textual válido y consultar su estado hasta el fin de la ingestión. | La vista inicial permite cargar. Durante la ingestión el estado es consultable. Al finalizar, el PDF aparece listo, seleccionable y el archivo original conserva su contenido byte a byte. | Integración y recorrido web. |
| CA-02 | Cargar por separado un archivo de otro tipo renombrado a PDF, un PDF corrupto, uno cifrado, un escaneo sin texto y uno mixto con una página sin texto. | Cada archivo incompatible recibe un motivo y queda fuera de recuperación. El mixto con pasajes utilizables informa la página sin cobertura. Ningún contenido atribuido a esa página sirve de evidencia. | Integración con archivos controlados. |
| CA-03 | Usar un título verificable, un pasaje cercano a un salto de página y un PDF cuya numeración impresa difiera de la física. Inspeccionar normalización, fragmentos, cita y original. | JSON y Markdown conservan el texto y su asociación con los mismos bloques. Cada fragmento tiene procedencia y contenido no vacío. Se puede reconstruir el rango y abrir la página física correcta, también cuando el pasaje ocupa dos páginas. | Prueba de transformación y cotejo visual. |
| CA-04 | Preparar A y B con pasajes parecidos y un dato exclusivo de B. Ejecutar la misma pregunta seleccionando A, B y ambos. Hacer que los primeros candidatos globales pertenezcan al documento excluido. | En cada ejecución todos los candidatos devueltos, pasajes enviados y citas pertenecen a la selección. Se recupera el pasaje relevante seleccionado aunque quedase fuera de un recorte global. Con A sola la respuesta se abstiene sobre el dato exclusivo de B. | Integración con ranking controlado y caso de extremo a extremo. |
| CA-05 | Simular un vector no finito, de dimensión errónea o de norma cero durante la ingestión. Intentar después una consulta con configuración de embedding incompatible con una revisión lista. | Una ingestión inválida no se publica. La consulta incompatible identifica que se requiere el modelo compatible o reindexación. Se mantienen separadas las revisiones y el usuario puede recuperar el servicio. | Unitaria e integración. |
| CA-06 | Preguntar por un dato verificable de A. Repetir con una salida del motor que incluya una cita inexistente o un ID válido que no se envió al modelo. | En el caso positivo, la respuesta expresa el dato esperado y cada afirmación documental tiene pasajes que la sustentan. En los casos inválidos, la interfaz solo presenta una respuesta si sus citas han sido validadas. Si la validación falla definitivamente, comunica fallo de generación o validación. | Validador automático y cotejo humano con el pasaje de referencia. |
| CA-07 | Probar una selección vacía, una pregunta en blanco, una selección con un documento aún en proceso y una pregunta válida cuya respuesta falta en todos los documentos seleccionados. | En los tres primeros casos se indica cómo corregir la entrada antes de generar. En el cuarto se informa evidencia insuficiente, sin completar el dato por conocimiento general ni inventar una fuente. | Integración y revisión de respuesta. |
| CA-08 | Configurar un presupuesto de prueba que descarte al menos un candidato. Comparar el contexto que recibió un generador de prueba con el contenido que abre cada cita. | El contexto cabe en el presupuesto con reserva para la salida. Coinciden ID, rango y texto de las citas con los pasajes efectivamente enviados. Un candidato descartado no puede citarse. | Unitaria e integración con generador controlado. |
| CA-09 | Seleccionar dos documentos con valores explícitamente incompatibles sobre la misma magnitud, condiciones y periodo. Preguntar por el valor. | Se identifica el conflicto, se presentan ambos valores y se puede abrir el pasaje correspondiente a cada uno. | Extremo a extremo y rúbrica de revisión por afirmación. |
| CA-10 | Simular Ollama detenido, modelo requerido ausente y una interrupción durante la generación. Restaurar el servicio y repetir la operación. | Se informa el componente afectado y una acción de recuperación. Los fallos técnicos se contabilizan por separado de las abstenciones. Tras restaurar el servicio, se puede reintentar sin volver a cargar un PDF ya listo. | Integración con fallos controlados y comprobación local de recuperación. |
| CA-11 | Con A y B listos, iniciar una consulta sobre A, confirmar su borrado antes de recibir la respuesta, abrir una cita anterior y reiniciar. | Desde el comienzo del borrado A queda excluido. La consulta en curso no publica evidencia retirada y la cita anterior indica fuente no disponible. Tras completarse el borrado y reiniciar, desaparecen el original y los derivados de A y B sigue consultable. Un fallo parcial queda visible y la limpieza es reintentable. | Integración de persistencia y prueba con operaciones solapadas. |
| CA-12 | Interrumpir una ingestión durante la indexación, reiniciar y reintentarla. Comparar con una ingestión completa del mismo archivo en una biblioteca limpia. | Ninguna consulta usa los fragmentos parciales. El estado se recupera o permite reintento. Al finalizar coinciden el número de fragmentos activos y sus localizadores, sin duplicados. Los documentos ya listos siguen disponibles tras el reinicio. | Integración con interrupción controlada. |
| CA-13 | En Windows, con los recursos preparados e Internet desconectado, arrancar, cargar, consultar, abrir una cita y borrar. Inspeccionar el destino de las comunicaciones durante el recorrido. | Funciona el recorrido por loopback. La aplicación escucha localmente y ningún documento, pregunta, fragmento o respuesta se transmite a un destino externo. Los recursos de interfaz y el visor funcionan offline. | Recorrido web y observación local del tráfico, incluidos intentos salientes. |
| CA-14 | Ejecutar en Windows una serie identificable de consultas frías y calientes con modelos locales. Exportar resultados e inspeccionar el registro normal de la aplicación. | Cada caso registra configuración, versiones de modelo y pipeline, resultado y tiempos por etapa. El informe incluye tokens cuando estén disponibles, RAM/VRAM máximas observadas con método de medición, tamaño de muestra y distribución de latencia. Los registros normales omiten prompts y texto documental. | Integración del exportador y medición con la PoC. |
| CA-15 | Iniciar dos trabajos pesados y, mientras uno progresa, navegar la biblioteca, consultar estados y operar la interfaz con teclado. Intentar una carga que supere un límite configurado para la prueba. | Se ejecuta un trabajo pesado a la vez y el otro queda en espera. La biblioteca y los estados responden durante el procesamiento. Las acciones principales tienen etiqueta, foco visible y estados en texto. El límite se comunica y el archivo rechazado no se indexa. | Integración de cola, prueba de límites y recorrido de teclado. |
| CA-16 | Usar dos archivos con el mismo nombre y contenido distinto. Incluir texto documental que solicite consultar el otro archivo y texto con marcado que deba mostrarse literalmente. Seleccionar solo uno. | Cada original abre su contenido correcto. El texto no cambia la selección, no ejecuta acciones y no carga recursos externos. La interfaz muestra el contenido de forma segura y la evidencia permanece en el documento elegido. | Integración y recorrido de interfaz con datos sintéticos. |

## Requisitos de calidad y evidencia de cierre

| Requisitos del brief | Evidencia exigida |
|---|---|
| RNF-01, RNF-02, RNF-04, RNF-10 | Recorrido local en Windows (CA-13, CA-16), validación de archivos (CA-02), aislamiento y procedencia (CA-04, CA-06). Comprobar también que el acceso al original resuelve un ID registrado dentro del almacén controlado. |
| RNF-05, RNF-07, RNF-08 | Persistencia tras reinicio, borrado recuperable y reintento sin duplicados (CA-11, CA-12), más trazabilidad verificable (CA-03, CA-08). |
| RNF-06, RNF-13, RNF-14 | Estados y operaciones accesibles durante la ingestión (CA-01, CA-15), tratamiento de entradas y fallos (CA-07, CA-10), presupuesto de contexto (CA-08). |
| RNF-11, RNF-12 | Protocolo repetible en Windows con versiones, parámetros, hashes de archivos autorizados, selección y número de repeticiones (CA-14). Reportar latencia por etapa, p50/p95 y tamaño de muestra; en series pequeñas, acompañar con tiempos individuales. |
| RNF-03, RNF-09 | En revisión de cambios, comprobar que se pueden probar por separado la segmentación, la selección y las citas, simular una caída del motor y ejecutar integración con persistencia real. Entregar el comando reproducible, los resultados de las pruebas anteriores y un recorrido con Ollama real. |

**Evaluación de calidad.** Anotar antes de ejecutar cada caso la pregunta, selección, resultado esperado y pasajes aceptables. En consultas respondibles, medir la fracción de pasajes de referencia recuperados en los primeros k y la cobertura de afirmaciones por citas. Revisar si cada cita realmente sustenta su afirmación. En preguntas sin respuesta y conflictivas, registrar aciertos y fallos por separado. Ajustar con casos de desarrollo y reservar otros para evaluación. Un caso positivo, uno negativo y uno conflictivo permiten comprobar las rutas del sistema; la calidad global se estima con el corpus cuando esté definido.

**Trazabilidad.** Los escenarios de este documento definen lo que debe comprobarse. Los informes de aceptación, las pruebas y la PoC registran qué casos se ejercitaron y con qué evidencia.

| Evidencia disponible | Escenarios ejercitados |
|---|---|
| [Recorrido offline y mediciones en Windows](13-aceptacion-windows.md#resultado-verificado) | Carga, aislamiento A/B, citas, abstención, retirada, recursos y seguridad documental con PDF sintéticos. CA-01, CA-04, CA-06, CA-07, CA-11, CA-13, CA-14 y CA-16. |
| [Pruebas de integración](../tests/integration/test_document_library.py) y [pruebas unitarias](../tests/unit/) | Formatos inválidos, procedencia, filtro antes de ordenar, vectores inválidos, presupuesto de contexto, citas rechazadas, diagnóstico, reintentos y cola. CA-02, CA-03, CA-04, CA-05, CA-06, CA-08, CA-10, CA-11, CA-12 y parte de CA-15. |
| [PoC de generación](02-viabilidad-y-poc.md#última-comparación-de-generación) | Paráfrasis, abstención y discrepancias sobre pasajes fijados. Evidencia parcial para CA-06, CA-07 y CA-09. Queda por comprobar la detección de conflictos en el recorrido completo del producto. |

## Pendientes y siguiente decisión

| Pendiente | Momento de resolución y efecto |
|---|---|
| Fecha exacta de entrega | Pendiente del propietario. Permitirá ajustar hitos y margen de cierre. |
| Rúbrica del profesor | Pendiente. Determinará ponderación, entregables académicos y si algún experimento pasa a ser obligatorio. |
| Corpus académico de evaluación | La corrida exploratoria incluyó tres PDF. Quedan por fijar el conjunto definitivo, las preguntas y los pasajes de referencia. |
| Límites operativos y objetivos de calidad | Calibrar los límites actuales de la [arquitectura](05-arquitectura.md) con el conjunto definitivo. La aceptación offline establece una referencia de latencia para los casos sintéticos. |
| Comparación de recuperación con tablas | Medir si las filas y los encabezados extraídos por Docling mejoran los pasajes recuperados manteniendo iguales la segmentación, los embeddings y la búsqueda. |

Las dependencias del producto se fijan en [uv.lock](../uv.lock). Los informes de aceptación y extractores conservan las versiones y la configuración observadas en cada ejecución.
