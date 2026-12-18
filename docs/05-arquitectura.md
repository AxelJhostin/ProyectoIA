# Arquitectura del MVP en Windows

**Arquitectura aprobada · 10 de diciembre de 2026.** El alcance, los componentes y el contrato HTTP inicial guían el desarrollo. Las mediciones disponibles corresponden a la PoC de consola.

La aplicación permite a una persona seleccionar PDF textuales, preguntar en español y comprobar la respuesta en el documento original. Se despliega como un monolito modular en Windows, con Ollama local y una única biblioteca. Cada consulta conserva la selección y la revisión de los documentos que aportaron evidencia.

## Despliegue y responsabilidades

```mermaid
flowchart LR
    subgraph PC["Windows · instalación individual"]
        UI["Navegador · biblioteca, consulta y fuentes"]
        subgraph APP["Aplicación Python · un proceso servidor"]
            API["FastAPI · interfaz y API"]
            JOB["Cola local · un trabajo pesado activo"]
            ING["Ingestión · pypdf y segmentación"]
            ASK["Consulta · búsqueda, contexto y validación"]
            STORE["Persistencia y acceso a originales"]
        end
        DB[("SQLite")]
        PDF["PDF originales"]
        OLL["Ollama · embeddings y generación"]
    end
    UI <-->|"HTTP por loopback"| API
    API --> JOB
    JOB --> ING
    JOB --> ASK
    API --> STORE
    ING --> STORE
    ASK --> STORE
    STORE --> DB
    STORE --> PDF
    ING --> OLL
    ASK --> OLL
```

| Decisión | Justificación y límite |
|---|---|
| Python, FastAPI, Pydantic y Uvicorn con un proceso servidor | Contratos de entrada y salida tipados y un único punto de arranque. El proceso coordina un ejecutor de capacidad uno, fuera del bucle de atención HTTP. La interfaz consulta el estado mientras se procesa un PDF. Verificar la capacidad de respuesta con CA-15. |
| HTML, CSS y JavaScript servidos por la aplicación | Una pantalla con biblioteca, consulta y evidencia. Recursos del mismo origen, disponibles offline. La cita muestra el pasaje y abre el PDF en la página física; ofrecer también el número de página si el visor del navegador ignora el salto. |
| `pypdf` y normalización por bloques | La PoC reconstruyó las seis páginas sencillas. Validar páginas mixtas, orden y rangos antes de ampliar formatos. Conservar títulos solo cuando sean identificables. |
| SQLite y archivos originales en una carpeta privada fuera del repositorio | Un único almacén transaccional para metadatos, revisiones y vectores. La búsqueda exacta tardó una mediana de 0,56 ms sobre seis páginas. Medir con el volumen objetivo antes de adoptar un índice especializado. |
| Ollama por HTTP local con `qwen3-embedding:0.6b` y `qwen3:8b` | Usar los modelos verificados, registrar sus digests y empezar con contexto 4096. Las mediciones del 8B llegaron a 15,47 GiB de RAM del sistema y 7,60 GiB de memoria dedicada en la serie literal inicial. Serializar ingestión y consulta, y medir de nuevo con navegador y servidor activos. |

El servicio se enlaza a `127.0.0.1`. El navegador solo llama a la aplicación. La API valida origen y host, usa identificadores internos para resolver archivos y trata las respuestas y los documentos como datos no confiables. El visor presenta texto escapado y recursos locales. El modelo recibe exclusivamente la pregunta y los pasajes autorizados, sin acceso a herramientas ni rutas.

### Elección de la interfaz

La biblioteca, la pregunta y las citas comparten una pantalla. La primera versión usa HTML semántico, CSS y módulos JavaScript en `web/`. FastAPI sirve los recursos junto a `/api/v1`. El equipo preparado puede iniciar la aplicación directamente, sin compilar recursos en cada arranque.

El criterio para revisar la decisión es la dificultad de mantener el estado coherente. Por ejemplo, al borrar una fuente durante una consulta, la biblioteca debe retirarla, la consulta debe descartar el resultado obsoleto y el visor debe invalidar la cita. Si estos cambios requieren sincronizar copias del estado en varias vistas, evaluar componentes con React, TypeScript y Vite. FastAPI puede servir la salida estática compilada. [Despliegue estático de Vite](https://vite.dev/guide/static-deploy.html)

Next.js permite exportar archivos estáticos y servirlos desde FastAPI. Su enrutamiento y las funciones de servidor aportarían más valor si el producto necesitara varias páginas con requisitos de renderizado distintos. Astro facilita páginas de contenido con zonas interactivas independientes. En esta pantalla las tres zonas comparten selección, estados de trabajos y evidencias. La decisión se basa en la complejidad de desarrollo; la PoC midió inferencia y recuperación, sin comparar frameworks. [Exportación estática de Next.js](https://nextjs.org/docs/app/guides/static-exports) · [Islas de Astro](https://docs.astro.build/en/concepts/islands/)

## Datos, revisiones y consistencia

| Registro | Datos e invariantes |
|---|---|
| Documento | ID, nombre de presentación, clave de almacenamiento generada, SHA-256, estado y revisión activa. Conservar el PDF byte a byte. |
| Revisión | Documento, versión del extractor, reglas de normalización y segmentación, digest del embedding, dimensión, tipo de vector e instrucciones de consulta. Una única revisión activa por documento. |
| Bloque | Revisión, orden, tipo, texto extraído, página física desde 1 y título si existe. Los rangos de texto se expresan como índices de caracteres con fin exclusivo. |
| Fragmento | Revisión, orden, intervalos de bloques, texto de búsqueda, vector normalizado `float32` y conteo de tokens con su método. Conservar las referencias a todas las páginas implicadas. |
| Trabajo documental | ID, documento, revisión de destino, etapa, intento y error recuperable. Permite reiniciar sin publicar fragmentos parciales. |
| Medición | ID de operación, versiones, duraciones, tokens y resultado técnico. El registro normal excluye preguntas, respuestas, rutas privadas y pasajes. |

El modelo de bloques se serializa a JSON y produce Markdown bajo demanda. Las citas apuntan a rangos del texto extraído, independientemente del formato elegido para el contexto. Las preguntas, respuestas y citas de sesión se mantienen en memoria con caducidad. Los documentos y los trabajos de ingestión y borrado sobreviven al reinicio.

### Ingestión y borrado

1. Validar firma, extensión, tamaño y límites de lectura. Escribir el archivo en una ubicación temporal controlada y calcular su hash. Promoverlo a una ruta interna y registrar documento y trabajo en una transacción. Un fallo entre disco y SQLite requiere reconciliar archivos huérfanos de esa operación al arrancar.
2. Extraer por página y anotar las páginas sin cobertura. Un archivo sin texto utilizable termina con un error explícito. Una página omitida en un documento mixto se indica en la biblioteca y se excluye de las citas.
3. Crear bloques y fragmentos sin perder procedencia. Solicitar embeddings por lotes con truncado desactivado. Comprobar cantidad, dimensión, finitud y norma. Una revisión incompleta queda invisible a las consultas.
4. Publicar en una transacción corta tras verificar la revisión y el estado del documento. Un reintento reemplaza el trabajo incompleto. Al arrancar, marcar como interrumpidos los trabajos en curso y permitir reintento. Cada hilo usa su propia conexión SQLite. Las llamadas a Ollama ocurren fuera de las transacciones.
5. Al confirmar el borrado, marcar el documento en retirada y excluirlo de toda lectura nueva en la misma transacción. Invalidar los resultados de sesión afectados. Después limpiar archivos y registros asociados de manera reintentable. Si Windows mantiene abierto el PDF, conservar el estado de retirada y mostrar que falta completar la limpieza. Un trabajo antiguo no puede volver a publicarlo.

La limpieza del original y el índice se ejecuta en la cola local. Tras retirar el original, una transacción borra el documento y sus derivados y deja un comprobante de finalización que contiene únicamente el ID del trabajo. Al reiniciar se reanudan los borrados que estaban en curso. Un fallo de borrado mantiene el documento fuera de la recuperación y ofrece un reintento. La extracción y la indexación comprueban estado y revisión antes de publicar.

**Índice vectorial.** «Indexar para búsqueda» encola los documentos ya extraídos y mantiene accesible su representación. La segmentación corta cada bloque en tramos de hasta 1000 caracteres, con preferencia por espacios, y conserva los rangos físicos. Como límite provisional, cada documento admite hasta 2000 fragmentos. Ollama calcula vectores en lotes de ocho, con truncado desactivado. La aplicación valida 1024 dimensiones, finitud y norma, normaliza los vectores y guarda sus componentes como BLOB `float32` de orden little-endian. El índice registra revisión, modelo, digest y versión del proceso. Los vectores completos y el estado «Listo para buscar» se publican juntos. Si falla o se interrumpe el trabajo, el PDF vuelve a «Texto extraído» y puede reindexarse. Los datos incompletos quedan fuera de la búsqueda.

**Compactación optativa.** En PowerShell, establecer `$env:CONSULTA_COMPACTAR_PAGINAS = '1'` antes de iniciar Uvicorn. «Indexar para búsqueda» y «Volver a indexar» guardan ahora una variante que reúne los bloques de cada página y reduce el espaciado para calcular embeddings y construir el contexto. Los índices ya publicados se leen según su versión, por lo que una biblioteca puede contener ambos formatos. Para regresar a la indexación por bloques, quitar la variable y reindexar los documentos que correspondan.

## Consulta y política de evidencia

```mermaid
sequenceDiagram
    participant U as Navegador
    participant A as Aplicación
    participant D as SQLite
    participant O as Ollama
    U->>A: Pregunta y selección explícita
    A->>D: Validar selección y fijar revisiones listas
    A-->>U: ID de consulta en cola
    A->>O: Embedding de la pregunta
    A->>D: Leer vectores de la selección y revisiones fijadas
    A->>A: Ordenar, deduplicar y ajustar al presupuesto
    alt Hay pasajes utilizables
        A->>O: Pregunta y pasajes con identificadores locales
        O-->>A: Estado, respuesta y citas
        A->>A: Validar estructura, citas y procedencia
    else Faltan pasajes utilizables
        A->>A: Marcar evidencia insuficiente
    end
    A->>D: Revalidar revisiones y disponibilidad
    U->>A: Consultar resultado
    A-->>U: Resultado y fuentes disponibles o error explícito
```

**Recuperación.** Rechazar selecciones vacías, parciales o incompatibles. Verificar de nuevo el ámbito al salir de la cola. Filtrar antes de ordenar por producto escalar de vectores normalizados. Empezar con dos pasajes como referencia de la PoC. El presupuesto debe incluir instrucciones, pregunta, procedencia y reserva de salida. Evitar deducir que falta evidencia a partir de un umbral de similitud sin calibrar.

Cuando la generación recibe dos interrogativas explícitas, puede calcular sus embeddings juntos en una segunda llamada y recuperar un pasaje por parte. Cada búsqueda usa el mismo conjunto de documentos, revisiones y modelo de embeddings. Para una causa que se pregunta de forma explícita, se prioriza la mención de la acción y su motivo entre los cuatro primeros candidatos de esa parte. Si las dos partes eligen el mismo pasaje o reproducen los candidatos globales, se conserva la búsqueda global con su orden original. El camino por partes se aplica a consultas de prosa sin fecha explícita. La búsqueda pública mantiene su ranking habitual. Los candidatos siguen sujetos al presupuesto común y se solicita abstención si falta respaldo para una parte.

Para las preguntas divididas, el validador comprueba además que un canal explícito como correo, teléfono o SMS esté mencionado en las citas. Si el respaldo falta, se aplica el mecanismo de recuperación de citas ya previsto para prosa.

**Segmentación de prosa.** Los bloques de la representación conservan su texto y sus offsets. Si una página del índice por bloques contiene al menos ocho bloques y la mitad son de hasta tres palabras, se reconstruyen pasajes continuos de esa página para los embeddings. La compactación aplica esa reconstrucción a todas las páginas con texto. Ambos modos prefieren cortar al final de una oración cuando el corte queda dentro de la segunda mitad del espacio disponible. Los pasajes reconstruidos conservan la correspondencia con los bloques originales. Las revisiones de índices anteriores siguen siendo consultables. «Volver a indexar» calcula los nuevos pasajes a partir de la representación existente.

**Generación.** `qwen3:8b` devuelve el estado, la respuesta y citas. La aplicación resuelve los extractos contra los fragmentos enviados y verifica el respaldo de las respuestas narrativas en una segunda llamada local. Puede recuperar una cita con diferencias de espacios cuando encuentra la misma secuencia literal en su fuente. Ante una salida narrativa inválida, inconclusa o sin respaldo, intenta una vez un esquema que selecciona identificadores de pasajes del contexto original. Los pasajes se resuelven a rangos del PDF y se vuelven a verificar antes de publicar. El fallo de conexión conserva el diagnóstico técnico. Ollama puede hacer su reintento interno por repetición. El presupuesto incluye las instrucciones y los pasajes del intento de recuperación. El contrato HTTP de las citas conserva los identificadores de fuente y la página física.

| Resultado público | Condición y presentación |
|---|---|
| `respuesta` | Al menos una cita verificable. Mostrar la respuesta y acceso directo a todos los pasajes citados. |
| `conflicto` | Mostrar las afirmaciones incompatibles atribuidas a sus fuentes. Exigir al menos dos pasajes distintos. La relevancia para el mismo atributo y condiciones se evalúa con casos anotados. |
| `insuficiente` | La evidencia seleccionada no permite responder. La aplicación usa su mensaje fijo de abstención y una lista de citas vacía, incluso si el modelo adjuntó texto o citas a ese estado. |
| Error técnico | Motor ausente, salida truncada, cita inválida o revisión retirada. Ocultar la respuesta inválida, explicar el motivo y permitir reintento cuando corresponda. |

**Límite demostrado.** El validador puede verificar que la cita se corresponde con el pasaje enviado. La pertinencia semántica y la detección de desacuerdo siguen siendo falibles. El usuario debe poder contrastar los fragmentos por fuente aunque el estado calculado sea incorrecto. Comprobar la literalidad del extracto y conservar por separado un eventual valor normalizado evita que «9» frente a «nueve» invalide una cita fiel. El MVP no necesita extraer un campo numérico adicional para cada respuesta.

## Contrato HTTP inicial

Rutas bajo `/api/v1`. Los trabajos documentales son persistentes y las consultas duran la sesión. El cliente consulta el estado mientras haya trabajo en curso y detiene el sondeo al completarse o fallar.

| Operación | Entrada y salida |
|---|---|
| `GET /health` | Estado de SQLite, Ollama y modelos requeridos, sin rutas privadas. |
| `GET /documents` | Lista de documentos con estado, páginas y cobertura parcial. |
| `POST /documents` | PDF por formulario multipart. Devuelve 202 con ID de documento y trabajo. |
| `GET /jobs/{id}` | Etapa, situación del trabajo y error recuperable si existe. |
| `POST /documents/{id}/retry` | Reintenta una extracción, indexación o limpieza fallida. Devuelve 202 con el ID del trabajo. |
| `DELETE /documents/{id}` | Excluye el documento inmediatamente y responde 202 con el trabajo de limpieza. El estado final es `eliminado`. Mientras se retira o hay un fallo de limpieza, el original y la representación responden 410. |
| `GET /documents/{id}/original` | Sirve el PDF autorizado por ID. El cliente usa la página de la cita como destino del visor. |
| `GET /documents/{id}/representation` | Devuelve bloques y páginas físicas de la revisión extraída. Acepta `format=json` o `format=markdown`. |
| `POST /documents/{id}/index` | Encola la construcción o reconstrucción del índice. Devuelve 202 con el ID del documento y su trabajo. |
| `POST /search` | Recibe `pregunta`, `documentos` y `top_k`. Devuelve pasajes ordenados con revisión, página, rangos de origen y similitud. SQLite filtra selección y revisiones listas compatibles antes del cálculo de similitud y el corte. Una selección incompleta o incompatible devuelve 409. |
| `POST /queries` | Pregunta y lista de IDs. Devuelve 202 con ID de consulta una vez validada la selección. |
| `GET /queries/{id}` | `en_cola`, `en_curso`, `finalizada` o `fallida`. El campo `resultado` contiene estado documental, respuesta y citas con ID, documento, revisión, página y rangos de origen. Las fuentes se revalidan al servir el resultado. Si se registró telemetría, `metricas` contiene `tiempos_ms` por etapa y `contadores` numéricos. |

Cada entrada de `rangos` trae `bloque_id`, `inicio`, `fin` exclusivo y el fragmento textual exacto de ese bloque. Los campos de nivel superior identifican el primer bloque y el intervalo que abarca la cita en la página física. `texto` es literal cuando la cita ocupa un bloque y compacto cuando ocupa varios. El visor abre la página del PDF original.

Una consulta fallida devuelve `error` con `codigo` y `mensaje` cuando hay diagnóstico disponible. Los errores HTTP se indican mediante el estado HTTP y `detail`. Una pregunta con evidencia insuficiente es una consulta completada.

El servidor mantiene en memoria hasta 32 consultas. Los resultados terminados caducan a los 20 minutos desde el envío y se pueden retirar antes para liberar un espacio. Los resultados de sesión se pierden al reiniciar.

## Orden de construcción

| Incremento verificable | Criterios de salida |
|---|---|
| Arranque local, biblioteca, carga y extracción | Implementado. La aceptación comprobó el original y las páginas de los PDF sintéticos. Las pruebas de integración cubren errores de entrada y diagnóstico. CA-01 a CA-03. |
| Índice persistente, selección y reintento | Implementado. Las pruebas de API con embeddings controlados comprueban el filtro A/B, la persistencia y el rechazo de vectores incompatibles o inválidos. La selección también se verificó con Ollama local. CA-04, CA-05 y CA-12. |
| Consulta, citas y visor | Verificados con Ollama local la abstención sin citas para A y la respuesta `ZAFIRO-482` con cita a la página física 3 de B. Queda pendiente evaluar paráfrasis y conflictos en el recorrido completo del producto. |
| Borrado y reintentos | Las pruebas de integración cubren el borrado durante una consulta y los reintentos. La aceptación confirmó que, al retirar B de la misma biblioteca, su original y representación dejaron de estar disponibles y su consulta previa se invalidó. A siguió disponible. CA-11, CA-12 y parte de CA-16. |
| Aceptación en Windows | Aprobada con 10 comprobaciones y 7 consultas válidas. [Evidencia, mediciones y procedimiento](13-aceptacion-windows.md). CA-13, CA-14 y CA-16. |

Los límites iniciales de 20 MiB y 200 páginas son provisionales. pypdf proporciona el texto por página y el código del proyecto asigna el orden, los bloques y sus rangos. El MVP conserva el texto de los títulos que aparecen en la extracción. La reconstrucción de jerarquías complejas y el OCR quedan para las fases de representación avanzada.

Las pruebas de lógica cubren rangos, selección, presupuesto y validación. Las de integración usan SQLite real, archivos controlados y fallos simulados del motor. La aceptación final usa Ollama y el navegador reales. Registrar por separado falsos conflictos, conflictos omitidos y abstenciones indebidas. El paso a producción de una variante requiere revisar las regresiones por pregunta.

### Evolución posterior al MVP

1. La [comparación de extracción](14-comparacion-extractores.md) y el [ranking con Ollama](15-evidencia-y-formatos.md#ranking-con-ollama) favorecen conservar pypdf. Tras [validar los rangos](15-evidencia-y-formatos.md#validación-de-rangos-y-citas), se integró la compactación como opción. El 14 de diciembre de 2026, con Ollama y el visor de Brave en Windows, una cita de diez bloques abrió la página física 3. La cita reprodujo la fila, pero el modelo confundió sus columnas y marcó un falso conflicto. Con bloques, la consulta de dos valores falló por falta de citas y la consulta de latencia se abstuvo. El índice por bloques sigue siendo el predeterminado. El informe comparativo local quedó en `local/integracion-rangos-20261214-205926/comparacion.json`.
2. La [comparación de formatos con Ollama](15-evidencia-y-formatos.md#generación-con-ollama) favorece conservar el JSON actual para presentar los pasajes al generador. Superó los cuatro casos sintéticos con citas válidas y sin reintentos.
3. La [comparación de recuperación](15-evidencia-y-formatos.md#resultados-de-recuperación-híbrida) midió vectores, FTS5/BM25 y RRF sobre doce preguntas. Se conserva el método vectorial. Con página compactada, RRF mejoró dos paráfrasis y perdió dos casos tabulares, con el mismo total de aciertos.
4. Incorporar primero relaciones estructurales verificables. Evaluar después relaciones semánticas con procedencia y la expansión acotada de contexto. Medir el beneficio antes de promover una técnica al producto.

**Decisiones pendientes.** Determinar los límites de páginas, tamaño, espera y contexto con el corpus definitivo. Quedan por confirmar la fecha exacta, la rúbrica y el corpus académico con sus preguntas y pasajes de referencia.

Referencias del proyecto: [requisitos y aceptación](03-requerimientos-y-reglas.md) y [evidencia de la PoC](02-viabilidad-y-poc.md).
