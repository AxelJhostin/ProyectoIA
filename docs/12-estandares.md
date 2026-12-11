# Estándares de código y pruebas

Cada cambio parte de un comportamiento verificable de los [criterios de aceptación](03-requerimientos-y-reglas.md). La [arquitectura](05-arquitectura.md) define los límites entre módulos. El [mapa del repositorio](../README.md) indica dónde trabajar.

## Código mantenible

- Usar nombres de código en inglés, con textos de usuario y documentación en español. Conservar las claves y estados públicos acordados en el contrato. En Python usar `snake_case` para funciones y `PascalCase` para tipos. En JavaScript usar `camelCase` para funciones y variables.
- Nombrar por intención y unidad. Por ejemplo, `page_number` empieza en 1 y `end_offset` excluye el carácter final. Anotar parámetros y retornos en Python. Reservar Pydantic para datos que cruzan límites y validar una vez en el punto de entrada.
- Mantener pequeñas las operaciones que cambian por motivos distintos. Una ruta HTTP valida la petición y llama al caso de uso. La elección de pasajes se puede probar con valores en memoria. SQLite, archivos, extracción y HTTP pertenecen a infraestructura.
- Introducir una abstracción cuando permita sustituir una dependencia real o probar un fallo. Usar funciones directas para cálculos y transformaciones. Explicar en comentarios las decisiones que puedan parecer extrañas al leer el código.
- Capturar excepciones específicas donde se conozca la recuperación. Conservar la causa técnica internamente y devolver un código estable. Mantener las transacciones cortas. Probar la idempotencia de las escrituras que admitan reintentos.
- Mantener rutas, modelos, tiempos de espera y límites configurables. Los eventos de diagnóstico registran identificadores, estados y métricas. El texto documental, los prompts y los secretos quedan fuera de los registros habituales.

## Interfaz

Separar el cliente HTTP, el estado de la pantalla y la representación de cada panel en módulos ES cuando exista ese comportamiento. Una sola fuente de estado conserva los documentos seleccionados, la consulta vigente y la cita abierta. Identificar cada petición para descartar respuestas tardías y cancelar el sondeo al terminar.

Usar HTML semántico, etiquetas y controles de teclado. Insertar el contenido documental como texto seguro. Comprobar con el navegador el foco al abrir y cerrar una cita, la invalidación tras borrar y el funcionamiento sin conexión. La API aplica las restricciones de acceso independientemente de la interfaz.

## Convenciones de prueba

| Nivel | Alcance y aislamiento | Ejemplos |
|---|---|---|
| `tests/unit/` | Funciones con entradas en memoria. Sin procesos, archivos privados ni red. | Selección antes del top-k, rangos multipágina, dimensión inválida, ID fuera del contexto. |
| `tests/integration/` | SQLite real en `tmp_path`, archivos sintéticos, API local en proceso y Ollama simulado. | Reabrir una biblioteca, reintentar una ingestión, simular una respuesta truncada y borrar durante una consulta. |
| [Aceptación en Windows](13-aceptacion-windows.md) | Script y comprobaciones en Edge, con Ollama local y una biblioteca de prueba aislada. | Cargar, consultar, abrir página física, comprobar abstención y borrar sin Internet. |

Los archivos siguen `test_<comportamiento>.py`. Cada prueba describe una condición y un resultado observable. Por ejemplo, `test_deleted_source_is_excluded_during_generation` verifica CA-11. Referenciar el CA en la descripción de la prueba cuando corresponda. Separar preparación, acción y comprobación. Parametrizar variaciones de una misma regla y compartir fixtures solo cuando representen la misma situación.

Para CA-11, detener el generador simulado antes de responder, retirar el documento y liberar la respuesta. Comprobar que la fuente ya no se presenta, que el intento queda identificado y que otro documento sigue disponible tras reiniciar. Coordinar con eventos para evitar esperas arbitrarias.

### Calidad de las respuestas

Con respuestas simuladas, exigir estados, pertenencia de citas y rangos exactos. Con inferencia real, comprobar el dato esperado y su atribución. Registrar por separado respuestas correctas, conflictos falsos, conflictos omitidos, abstenciones correctas e indebidas y errores técnicos. Una cita literal puede ser irrelevante. Revisar el sentido por pregunta y conservar las condiciones de evaluación.

## Comprobaciones desde la raíz

`pyproject.toml` configura pytest y Ruff para el producto. Ejecutar desde el entorno de desarrollo preparado según el README. Una colección vacía se registra como pendiente.

```powershell
python -m pytest -q
ruff check src tests
ruff format --check src tests
git diff --check
```

Para una tarea concreta, empezar por el archivo afectado o seleccionar el comportamiento con `-k`. Por ejemplo, `python -m pytest -q -k retirement` comprueba la invalidación de citas al retirar un documento. La aceptación con el navegador y los benchmarks de la PoC se ejecutan por separado. [Procedimiento de aceptación](13-aceptacion-windows.md)

## Cierre de un incremento

Revisar el cambio y los archivos nuevos, indicar qué CA se cubrieron y qué quedó pendiente. Registrar el comando y el resultado real, incluidos los fallos. Si cambia una regla pública, actualizar el contrato y su prueba en el mismo incremento. Al actualizar dependencias, comprobar que el entorno se pueda preparar desde el archivo de bloqueo versionado. [uv.lock](../uv.lock)

Documentar qué lógica implementa el proyecto, qué resuelven las bibliotecas o modelos preentrenados y cómo comprobar el resultado. Al incorporar un algoritmo, explicar sus entradas, decisiones, salidas y limitaciones junto al módulo o en su apartado de arquitectura. El propietario debe poder reproducir y defender la implementación con un ejemplo pequeño y sus pruebas.
