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

**Generación.** La referencia es el prompt `ADJUSTED` de [confirmar.py](../poc/confirmar.py), con una sola llamada al generador por consulta que tenga evidencia. El modelo propone el estado y citas literales con identificadores efímeros. La aplicación conserva una tabla de correspondencia entre cada ID, revisión, página, bloque y rango enviado. El contrato de la aplicación es independiente del prompt y de la forma interna de cada experimento.

| Resultado público | Condición y presentación |
|---|---|
| `respuesta` | Al menos una cita verificable. Mostrar la respuesta y acceso directo a todos los pasajes citados. |
| `conflicto` | Mostrar las afirmaciones incompatibles atribuidas a sus fuentes. Exigir al menos dos pasajes distintos. La relevancia para el mismo atributo y condiciones se evalúa con casos anotados. |
| `insuficiente` | La evidencia seleccionada no permite responder. Usar un mensaje de abstención sin datos inventados y una colección de citas vacía. |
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
| `POST /documents/{id}/retry` | Reanuda una operación fallida sin crear dos revisiones activas. Devuelve el ID del trabajo. |
| `DELETE /documents/{id}` | Excluye el documento inmediatamente y responde 202 con trabajo de limpieza. |
| `GET /documents/{id}/original` | Sirve el PDF autorizado por ID. El cliente usa la página de la cita como destino del visor. |
| `POST /queries` | Pregunta y lista de IDs. Devuelve 202 con ID de consulta una vez validada la selección. |
| `GET /queries/{id}` | En cola, en curso, finalizada o fallida. Al finalizar incluye estado documental, respuesta y fuentes con ID de cita, documento, revisión, página o rango y texto exacto. Revalidar fuentes al servir el resultado. |

Los errores llevan código estable, mensaje comprensible e ID de operación. Distinguir petición inválida, recurso inexistente o retirado, revisión incompatible y motor indisponible. Una pregunta con evidencia insuficiente es una consulta completada.

## Orden de construcción

| Incremento verificable | Criterios de salida |
|---|---|
| Arranque local, biblioteca, carga y extracción | Comprobar original, páginas y errores de entrada. CA-01 a CA-03 y diagnóstico de CA-10. |
| Índice persistente, selección y reintento | Reabrir, interrumpir, reintentar y demostrar aislamiento A/B. CA-04, CA-05, CA-12 y CA-15. |
| Consulta, citas y visor | Revisar una paráfrasis, ausencia, coincidencia y desacuerdo real sobre PDF. CA-06 a CA-10. |
| Borrado y aceptación en Windows | Retirar una fuente en plena consulta, medir con interfaz abierta y ejecutar el recorrido desconectado. CA-11, CA-13, CA-14 y CA-16. |

Las pruebas de lógica cubren rangos, selección, presupuesto y validación. Las de integración usan SQLite real, archivos controlados y fallos simulados del motor. La aceptación final usa Ollama y el navegador reales. Registrar por separado falsos conflictos, conflictos omitidos y abstenciones indebidas. El paso a producción de una variante requiere revisar las regresiones por pregunta.

**Decisiones pendientes.** Determinar los límites de páginas, tamaño, espera y contexto con el corpus acordado. La recuperación híbrida se evaluará sobre el mismo conjunto de fragmentos cuando el flujo base sea estable. La fecha exacta, la rúbrica y el corpus académico continúan abiertos.

Referencias del proyecto: [requisitos y aceptación](03-requerimientos-y-reglas.md) y [evidencia de la PoC](02-viabilidad-y-poc.md).
