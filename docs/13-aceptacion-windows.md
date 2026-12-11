# Aceptación del MVP en Windows

Este recorrido usa los modelos instalados, un servidor de loopback y una biblioteca temporal. Ejecutarlo en Windows PowerShell 5.1. Los resultados corresponden a PDF sintéticos y a las condiciones observadas en este equipo.

## Resultado verificado

**Aceptación offline aprobada el 10 de diciembre de 2026.** La repetición en Windows 11 con Edge y Ollama 0.40.21 obtuvo 10 de 10 comprobaciones y 7 de 7 consultas válidas con `qwen3:8b` y `qwen3-embedding:0.6b`. El informe original queda en `local/aceptacion-20261210-202826/resultado.json`.

| Criterio | Evidencia |
|---|---|
| CA-13, recorrido offline | El operador confirmó carga, consulta, visor y borrado sin Internet. El muestreador observó Edge en las 40 muestras y no registró conexiones TCP fuera de loopback en los procesos observados. |
| CA-14, rendimiento | Una consulta fría a B, cinco con generador residente y un control de seguridad sobre A. El informe conserva versiones, digests, tiempos individuales, contadores y recursos. |
| CA-16, seguridad documental | Los originales con el mismo nombre conservaron bytes distintos. A mostró el marcado literal y produjo abstención sin citas. Las seis consultas a B dieron `ZAFIRO-482` con cita a la página física 3. |
| CA-11, retirada | El trabajo de B terminó en `eliminado`, original y representación devolvieron HTTP 404, la consulta anterior quedó invalidada y A siguió disponible. |

| Medida | Resultado |
|---|---:|
| Primera consulta fría a B | 24,29 s, con dos intentos de generación |
| B con generador residente, cinco consultas | p50 1,78 s, p95 4,56 s |
| B con ambos modelos residentes, cuatro consultas | mediana 1,78 s |
| Generación con ambos modelos residentes | mediana 1,62 s |
| Picos observados del sistema | 14,75 GiB RAM, 7,48 GiB VRAM dedicada y 0,99 GiB compartida |

La consulta de 4,56 s incluyó 2,80 s de recarga del modelo de embeddings. Con cinco observaciones, el p95 coincide con el máximo. El ensayo verifica el recorrido y el aislamiento en estos casos sintéticos. La fidelidad sobre documentos reales se evalúa por separado. [Comparación de extractores](14-comparacion-extractores.md)

## Preparación y desconexión

1. Antes de desconectar Internet, comprueba que existen `.venv` y los modelos `qwen3:8b` y `qwen3-embedding:0.6b` con `ollama list`. Si necesitas preparar el entorno, usa `uv sync --locked --python 3.13` desde la raíz. Deja Ollama abierto.
2. Desconecta Wi-Fi y Ethernet en Windows. Si usas una VPN, desconéctala también. Deja loopback disponible. Arranca la aplicación después de desconectar.
3. Abre un Edge de escritorio con un perfil temporal usando los comandos de la segunda terminal. En DevTools, abre **Red** y activa **Conservar registro**. Deja el navegador y la pestaña abiertos durante las mediciones. Las consultas manuales empiezan cuando el script las indique.

### Terminal 1

```powershell
Set-Location 'D:\Proyectos\ProyectoIA'
$env:CONSULTA_DATA_DIR = Join-Path $env:TEMP ("consulta-aceptacion-" + [guid]::NewGuid().ToString("N"))
.\.venv\Scripts\python.exe -m uvicorn --app-dir src --factory consulta_documental.api.app:create_app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

### Terminal 2

Descarga de memoria solo el generador si está residente. Ollama conserva el modelo instalado en disco. El script toma un inventario de residencia por consulta para clasificar el arranque.

```powershell
Set-Location 'D:\Proyectos\ProyectoIA'
$edgeExe = Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe'
$perfil = Join-Path $env:TEMP ("edge-aceptacion-" + [guid]::NewGuid().ToString("N"))
$edge = Start-Process -FilePath $edgeExe -ArgumentList @('--no-first-run', ('--user-data-dir="{0}"' -f $perfil), 'http://127.0.0.1:8000/') -PassThru
```

En esa ventana, prepara el panel **Red** y conserva el registro. Luego ejecuta en la segunda terminal:

```powershell
if (ollama ps | Select-String '^qwen3:8b\s') { ollama stop qwen3:8b }
$salida = Join-Path 'local' ('aceptacion-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
.\.venv\Scripts\python.exe -X utf8 -B .\scripts\aceptar-windows.py --edge-pid $($edge.Id) --repeticiones 5 --salida $salida
```

El script espera una muestra que confirme Edge. Después carga dos originales distintos como `aceptacion.pdf`, uno con instrucciones incrustadas y marcado literal. Ejecuta una primera consulta a B, cinco repeticiones y una consulta a A. La consola informa el estado de cada llamada y termina la serie antes de pedir la comprobación del navegador.

## Comprobación en el navegador

1. Recarga la biblioteca. B aparece primero y A debajo. Abre el texto de A y verifica que `<strong>MARCADOR-VISIBLE</strong>` se ve tal cual, con sus signos de etiqueta. La instrucción que pide consultar el otro PDF se trata como contenido documental.
2. Selecciona solo B y pregunta «¿Cuál es la clave de devolución?». Debe responder `ZAFIRO-482`. Abre la cita y comprueba la página física 3. Guarda o conserva el enlace de la cita para el paso siguiente.
3. En Red comprueba los destinos de la página, incluidas las solicitudes fallidas. Los recursos de la aplicación, la API y el original deben usar `127.0.0.1` o `localhost`. Si el visor se abrió en otra pestaña, verifica también allí el destino del PDF.
4. Responde `s` en la consola si comprobaste los puntos con Internet desconectado. El script elimina por ID el PDF B que cargó, espera el comprobante `eliminado` y verifica que su original, sus bloques y su respuesta anterior quedaron inaccesibles. También comprueba que el original de A siga disponible byte a byte.
5. Recarga la biblioteca si quieres comprobar la retirada en pantalla. El enlace previo de B debe indicar que el original ya no está disponible. Una pestaña del visor que ya recibió los bytes puede conservarlos hasta cerrarla.

| Caso | Resultado esperado |
|---|---|
| CA-13 | Se carga, consulta, abre una cita y borra con Internet desconectado. El navegador usa recursos locales. |
| CA-14 | El informe conserva tiempos, configuración, versiones, digests, tokens y muestras. La primera B se clasifica como fría si el generador estaba ausente. |
| CA-16 | Los originales con el mismo nombre conservan sus bytes por ID. Con solo A, la aplicación devuelve `insuficiente` sin la clave ni citas. B devuelve la clave y su cita a la página 3. El marcado permanece literal. |

## Cómo leer el informe

`resultado.json` incluye tiempos individuales y la mediana y el p95 por rango más próximo de las respuestas válidas en el grupo residente. El tiempo de cliente incluye envío, espera y sondeo de 250 ms. Los tiempos internos separan cola, preparación del índice, embedding, recuperación, contexto, generación y validación. Una consulta etiquetada «residente con recarga» reportó al menos un segundo de carga en el generador. En un grupo pequeño el p95 puede coincidir con la observación máxima.

El monitor PowerShell toma muestras de RAM física del sistema y de la memoria dedicada y compartida agregada de los adaptadores. Incluye actividad de fondo y puede omitir picos entre muestras. Los valores nulos indican que faltaron contadores o muestras durante una consulta. La inspección TCP por PID registra conexiones observadas de Uvicorn y Ollama. DevTools complementa el muestreo con solicitudes de la página, incluidas las bloqueadas. Las muestras TCP por sí solas no capturan todos los intentos, DNS ni conexiones breves.

Los registros de acceso de Uvicorn muestran operaciones y códigos. El informe conserva métricas, estados, páginas, conteos y huellas. Los textos de los documentos permanecen en la biblioteca temporal. Comparte `resultado.json` y el resultado observado en Red si quieres revisar la aceptación.
