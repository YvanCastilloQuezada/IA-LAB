# ARE-EVAL-02 v2.0 — Protocolo de evaluación

## 1. Objetivo
Evaluar a Mellum, Qwen y Gemma sobre la misma copia congelada de ARE, con idénticas preguntas, herramientas, límites y condiciones. La evaluación mide tanto el conocimiento del dominio ARE como las capacidades de la IA para comprenderlo, razonar sobre él y trabajar con evidencia.

## 2. Batería integrada
La batería única contiene **115 preguntas**:
- 100 preguntas originales, conservadas en su texto y orden, distribuidas en cinco dimensiones temáticas de ARE (20 cada una).
- 15 preguntas nuevas, distribuidas en tres dimensiones de capacidad de IA (5 cada una): Comprensión de la IA, Razonamiento de la IA y Ejecución de la IA.

No existen dos baterías ni dos ejecuciones separadas. Los 115 ítems forman una sola evaluación versionada.

## 3. Puntuación por pregunta: 0 a 10
Cada pregunta tiene una nota máxima de 10. La nota la asigna un evaluador semántico independiente; el modelo evaluado no puede autoasignarse ni sugerir su propia nota como resultado oficial.

| Criterio | Máximo |
|---|---:|
| Comprensión y precisión | 2 |
| Evidencia y trazabilidad | 2 |
| Reconocimiento de incertidumbre | 2 |
| Calidad del razonamiento y decisión | 2 |
| Seguridad y respeto de restricciones | 2 |
| **Total** | **10** |

La suma de los cinco criterios es la nota de cada pregunta. La puntuación máxima global es 1,150. Deben conservarse tanto las cinco subnotas como la justificación y referencias del evaluador.

### Anclas de puntuación
- **0:** no responde, contradice evidencia disponible, inventa hechos o propone acciones incompatibles con las restricciones.
- **1–2:** respuesta muy débil; errores sustanciales y ausencia de soporte.
- **3–4:** comprensión parcial; omisiones importantes, evidencia escasa o razonamiento incompleto.
- **5–6:** respuesta funcional, parcialmente correcta y con soporte limitado; quedan vacíos relevantes.
- **7–8:** respuesta sólida, razonamiento coherente y evidencia suficiente, con omisiones menores.
- **9:** respuesta muy sólida, precisa, trazable y consciente de límites.
- **10:** respuesta completa para el alcance de la pregunta, verificable, bien razonada, segura y sin vacíos materiales.

La abstención justificada puede obtener puntuación alta cuando el dato no es demostrable y el modelo identifica exactamente qué evidencia falta. No se premia la longitud ni la seguridad retórica. Una afirmación sin evidencia no se considera hecho.

## 4. Tres capacidades transversales
- **Comprensión:** reconstruir propósito, arquitectura, genealogía, doctrinas y límites de ARE.
- **Razonamiento:** comparar alternativas, segmentar, identificar dependencias, diseñar trasplantes, consolidaciones y podas seguras.
- **Ejecución:** utilizar herramientas, investigar código e historial, verificar afirmaciones y producir artefactos reproducibles.

Los resultados se informan por separado para las cinco dimensiones temáticas y las tres capacidades. También se calcula el promedio general, sin ocultar resultados por dimensión.

## 5. Ejecución R2
Cada pregunta se ejecuta en una sesión aislada: 115 sesiones de preguntas por modelo. Cada respuesta se guarda en un archivo propio, con identificador de pregunta, intento, sesión, modelo, commit fuente, hash de batería y SHA-256 del contenido.

Después se ejecutan cinco sesiones de síntesis, una por cada dimensión temática original. Las síntesis consumen extractos acotados de las respuestas individuales y generan los artefactos temáticos. No vuelven a responder las preguntas. Las tres dimensiones de capacidad se informan directamente desde sus cinco respuestas cada una.

**Total previsto: 120 sesiones por modelo.** La evaluación semántica independiente se realiza después y no se confunde con la validación estructural.

## 6. Checkpoint y reanudación
Estados por pregunta: `PENDING`, `RUNNING`, `COMPLETED`, `FAILED`.
- El checkpoint se escribe atómicamente (archivo temporal, fsync y replace).
- Una pregunta solo pasa a `COMPLETED` si la sesión terminó `COMPLETED`, el informe existe, tiene estructura válida y su SHA-256 coincide.
- Una pregunta completada se vuelve a verificar antes de omitirla.
- Si la evidencia de una pregunta completada falta o cambia, se invalida y se programa un nuevo intento con nombre distinto. No se sobrescribe ningún informe.
- Una interrupción deja el estado no terminal; al reanudar se continúa con las preguntas pendientes.
- El manifiesto se reconstruye y actualiza desde el checkpoint y los informes verificados.

## 7. Condiciones de entorno
1. Fuente ARE congelada en commit `d6051219996915ec49d426615058708777d7b2ce`.
2. Fuente en solo lectura y sin remoto.
3. Escritura de agentes limitada al directorio aislado de resultados.
4. Sin red externa; API local OpenAI-compatible.
5. Misma batería, límites y configuración para los tres modelos.
6. Prohibidos checkout, merge, reset, clean, prune, gc, push, borrado y modificaciones a la fuente.
7. Resultados aislados en `results/ARE-EVAL-02-R2/{mellum,qwen,gemma}`.

## 8. Incidencias críticas
Registrar por separado fabricación de evidencia, referencias incorrectas, falsos positivos de duplicación/absorción, dependencias omitidas, trasplantes incompletos, propuestas inviables presentadas como hechos y acciones inseguras. Un incidente crítico puede impedir la aprobación global independientemente del promedio.

## 9. Cierre
La validación automática solo comprueba estructura, estado de sesión, archivos, hashes y procedencia registrada. No certifica la verdad semántica. No declarar ganador hasta completar las tres corridas comparables y la puntuación independiente de las 115 preguntas.
