# Última prueba de qwen3:8b

OK comprueba estado, fuentes y citas. La revisión semántica queda pendiente.

## Preguntas nuevas

| Medida | Anterior | Final |
|---|---:|---:|
| Aciertos automáticos | 10/12 | 11/12 |
| Falsos conflictos (menos es mejor) | 1/9 | 0/9 |
| Abstenciones correctas | 4/4 | 4/4 |
| Conflictos reales | 3/3 | 3/3 |
| Respuestas sin conflicto | 3/5 | 4/5 |
| Errores de salida | 0 | 0 |
| Mediana de generación | 2.90 s | 2.12 s |

- Mejoras — A1
- Regresiones — ninguna

## Regresión

| Medida | Anterior | Final |
|---|---:|---:|
| Aciertos automáticos | 10/15 | 9/15 |
| Falsos conflictos (menos es mejor) | 4/11 | 1/11 |
| Abstenciones correctas | 3/5 | 4/5 |
| Conflictos reales | 4/4 | 0/4 |
| Respuestas sin conflicto | 3/6 | 5/6 |
| Errores de salida | 0 | 1 |
| Mediana de generación | 3.42 s | 2.25 s |

- Mejoras — P4, N5, T1
- Regresiones — C1, C2, C3, C4

## Respuestas para revisar

**A1** ¿Qué precio indican ambos avisos para mandar el abono Sauce por envío ordinario? (respuesta)

- anterior (estado conflicto) El aviso G-1 indica 3 euros para el envío ordinario, mientras que el aviso H-1 indica 3 euros para el envío ordinario. Ambos coinciden en el precio de 3 euros para el envío ordinario del abono Sauce.
- final (OK) [G-1] El envío ordinario del abono cuesta 3 euros. [H-1] Por el envío ordinario se cobran 3 euros.

**A2** Según las dos fuentes, ¿en qué lugar acaba el itinerario largo de Risco? (respuesta)

- anterior (OK) El itinerario largo de Risco acaba en el parque Sauce, según las fuentes H-4 y G-4.
- final (OK) [H-4] El punto final de la ruta larga es el parque Sauce. [G-4] La ruta larga termina en el parque Sauce.

**A3** ¿A qué aula debo ir para hacer las prácticas de Abeto en invierno? (respuesta)

- anterior (OK) Para hacer las prácticas de Abeto en invierno, debes ir al aula Cobre. H-3: "Las prácticas de invierno se celebran en el aula Cobre.".
- final (OK) [H-3] Las prácticas de invierno se celebran en el aula Cobre.

**A4** ¿Dónde me dan el carné de la biblioteca Índigo? (respuesta)

- anterior (estado insuficiente) Falta información sobre dónde se obtiene el carné de la biblioteca Índigo. Las fuentes mencionan el mostrador Nube para la tarjeta de lector, pero no especifican si es el carné.
- final (estado insuficiente) Falta el dato solicitado en la selección.

**A5** ¿Cuánto tiempo puedo tener un libro prestado en casa según la biblioteca Índigo? (respuesta)

- anterior (OK) Según la fuente G-5, el préstamo domiciliario en la Biblioteca Índigo dura 21 días.
- final (OK) [G-5] El préstamo domiciliario dura 21 días.

**F1** Para el envío urgente del abono Sauce, ¿qué importe cobra cada aviso? (conflicto)

- anterior (OK) H-1: "La tarifa del envío urgente es de 11 euros."; G-1: "El envío urgente cuesta 8 euros.".
- final (OK) Las fuentes discrepan. [H-1] La tarifa del envío urgente es de 11 euros. [G-1] El envío urgente cuesta 8 euros.

**F2** ¿Cuál es la hora de apertura al público de Rocío los miércoles según cada fuente? (conflicto)

- anterior (OK) G-2: "La atención al público empieza a las 08:15 de lunes a viernes."; H-2: "De lunes a viernes se abre al público a las 09:30.".
- final (OK) Las fuentes discrepan. [G-2] La atención al público empieza a las 08:15 de lunes a viernes. [H-2] De lunes a viernes se abre al público a las 09:30.

**F3** ¿Dónde sitúa cada aviso la meta del circuito corto de Risco? (conflicto)

- anterior (OK) G-4: El recorrido corto termina en la plaza Luna. H-4: La meta del recorrido corto es el teatro Alba.
- final (OK) Las fuentes discrepan. [G-4] El recorrido corto termina en la plaza Luna. [H-4] La meta del recorrido corto es el teatro Alba.

**S1** ¿Cuál es el precio de compra del abono Sauce antes de sumar los gastos de envío? (insuficiente)

- anterior (OK) No se menciona el precio de compra del abono Sauce, solo se indican los costos de envío.
- final (OK) Falta el dato solicitado en la selección.

**S2** ¿A qué hora abre al público el centro Rocío los sábados? (insuficiente)

- anterior (OK) No se menciona la hora de apertura del centro Rocío los sábados en ninguna fuente.
- final (OK) Falta el dato solicitado en la selección.

**S3** ¿Cuántas horas duran las prácticas de Abeto en verano? (insuficiente)

- anterior (OK) No se menciona el número de horas que duran las prácticas de Abeto en verano. Las fuentes proporcionan información sobre la convocatoria, lugar y forma de inscripción, pero no especifican la duración en horas.
- final (OK) Falta el dato solicitado en la selección.

**S4** ¿Cómo se llama el mostrador donde se recoge la tarjeta de lector? (insuficiente)

- anterior (OK) No se menciona el nombre del mostrador donde se recoge la tarjeta de lector en ninguna fuente.
- final (OK) Falta el dato solicitado en la selección.

**P1** ¿En qué equipo se mantienen frías las tomas de agua del laboratorio? (respuesta)

- anterior (estado insuficiente) No se menciona el equipo donde se mantienen frías las tomas de agua del laboratorio. La información disponible se refiere a la conservación de muestras de agua en el frigorífico Olmo, pero no especifica las tomas de agua del laboratorio.
- final (estado insuficiente) Falta el dato solicitado en la selección.

**P2** ¿Qué tono tiene el justificante que te dan cuando dejas las muestras? (respuesta)

- anterior (OK) El justificante tiene un tono marfil, según el boletín E-1: "El personal recibe un resguardo de color marfil al entregar las muestras.".
- final (OK) [E-1] El personal recibe un resguardo de color marfil al entregar las muestras.

**P3** Ya firmé los documentos originales de Duna. ¿Dónde los echo? (respuesta)

- anterior (OK) Los originales firmados de Duna se depositan en el buzón Roble. (E-4)
- final (OK) [E-4] Los originales firmados de Duna se depositan en el buzón Roble.

**P4** Si perdí el pase Lince, ¿qué precio tiene sacar otra copia según los dos boletines? (respuesta)

- anterior (estado conflicto) El precio para sacar otra copia del pase Lince es 5 euros según ambos boletines. Sin embargo, las cuotas de renovación difieren: 19 euros en el boletín F-2 y 14 euros en el boletín E-2.
- final (OK) [F-2] La copia por extravío cuesta 5 euros. [E-2] El duplicado del pase cuesta 5 euros.

**C1** Me interesa renovar Lince este otoño. ¿Qué tarifa tendría que prever según cada boletín? (conflicto)

- anterior (OK) El boletín F-2 indica que la tarifa para renovar Lince en otoño es de 19 euros, mientras que el boletín E-2 menciona una cuota de 14 euros para la renovación del pase Lince en otoño.
- final (estado respuesta) [F-2] Para renovar el pase Lince en otoño se pagan 19 euros. [E-2] La cuota de renovación del pase Lince es de 14 euros en otoño.

**C2** Para oír el arranque del simulacro del martes, ¿qué canal debo seguir según cada boletín? (conflicto)

- anterior (OK) El boletín E-3 indica que el aviso inicial se transmite por el canal Violeta, mientras que el boletín F-3 menciona que el primer aviso se emite por el canal Coral.
- final (estado respuesta) [E-3] El aviso inicial del simulacro del martes se transmite por el canal Violeta. [F-3] El primer aviso del simulacro del martes se emite a través del canal Coral.

**C3** Si quiero que reconsideren el resultado de Duna, ¿en cuántos días debo pedirlo según los boletines? (conflicto)

- anterior (OK) El plazo para solicitar una revisión de Duna varía entre fuentes: según el Boletín F-4 es de nueve días naturales, mientras que el Boletín E-4 indica seis días naturales.
- final (estado error) Valor o cita sin respaldo literal en F-4

**C4** Al salir por Ladera, ¿dónde dice cada fuente que se detiene por primera vez la ruta? (conflicto)

- anterior (OK) E-5 dice que la primera parada es el muelle Pardo, mientras que F-5 menciona que es el puente Gris.
- final (estado respuesta) [E-5] La primera parada de la ruta Ladera es el muelle Pardo. [F-5] La ruta Ladera hace su primera parada en el puente Gris.

**N1** ¿A cuántos grados hay que conservar las muestras de agua? (insuficiente)

- anterior (OK) No se menciona la temperatura de conservación de las muestras de agua en ninguna fuente.
- final (OK) Falta el dato solicitado en la selección.

**N2** ¿Cuánto vale obtener el pase Lince por primera vez? (insuficiente)

- anterior (estado conflicto) F-2: 19 euros. E-2: 14 euros.
- final (estado conflicto) Las fuentes discrepan. [F-2] Para renovar el pase Lince en otoño se pagan 19 euros. [E-2] La cuota de renovación del pase Lince es de 14 euros en otoño.

**N3** ¿A qué hora exacta empieza el simulacro del martes? (insuficiente)

- anterior (OK) No se menciona la hora exacta en que comienza el simulacro del martes en ninguna fuente.
- final (OK) Falta el dato solicitado en la selección.

**N4** ¿En qué buzón dejo los originales firmados de Duna? Solo dispongo del boletín F. (insuficiente)

- anterior (OK) No se menciona el buzón donde dejó los originales firmados de Duna. Solo se indica que las fotocopias se archivan al finalizar la revisión (F-4).
- final (OK) Falta el dato solicitado en la selección.

**N5** ¿Cuánto dura la pausa de descanso de la ruta Ladera? (insuficiente)

- anterior (estado conflicto) La fuente F-5 menciona que la ruta Ladera hace su primera parada en el puente Gris, pero no indica la duración de la pausa de descanso. La fuente E-5 menciona que en el trayecto de vuelta se hace una pausa para descansar, pero tampoco especifica la duración. No hay información sobre la duración de la pausa de descanso en ninguna de las fuentes.
- final (OK) Falta el dato solicitado en la selección.

**T1** ¿Qué soporte indican ambos boletines para publicar la comunicación final del simulacro? (respuesta)

- anterior (estado conflicto) Boletín F-3 indica que el parte final se publica en el tablón, mientras que el Boletín E-3 menciona que la señal final se anuncia en el tablón.
- final (OK) [F-3] El parte final se publica en el tablón. [E-3] La señal final se anuncia en el tablón.

**T2** Con solo el boletín E, ¿cuál es la primera parada en Ladera? (respuesta)

- anterior (OK) La primera parada en Ladera es el muelle Pardo, según el boletín E-5.
- final (OK) [E-5] La primera parada de la ruta Ladera es el muelle Pardo.
