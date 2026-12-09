# ROADMAP — IA-LAB ↔ IA-ARE

**Repositorio canónico:** `YvanCastilloQuezada/IA-LAB`  
**Rama de trabajo:** `integration/are-c51`  
**Versión:** 1.0.0  
**Fecha:** 2026-12-08  
**Estado:** ROADMAP BASELINE — propuesta consolidada; no equivale a implementación ni certificación.

> Este documento reúne las líneas de trabajo acordadas para que IA-LAB sea el laboratorio central de experimentación, entrenamiento, evaluación y calibración de modelos, conectado bidireccionalmente con IA-ARE. Es una guía viva: cada elemento debe cambiar de estado únicamente con evidencia verificable.

---

## 1. Objetivo rector

Construir IA-LAB como plano de control experimental independiente que permita:

1. Registrar modelos, artefactos, runtimes, hardware y configuraciones.
2. Evaluar modelos con baterías reproducibles y criterios comunes.
3. Calibrar prompts y parámetros mediante experimentos A/B y optimización controlada.
4. Ejecutar entrenamiento o fine-tuning cuando la arquitectura, memoria y runtime lo permitan.
5. Gestionar memoria de recuperación y memoria de trabajo sin crear motores duplicados.
6. Recibir solicitudes de evaluación desde IA-ARE y devolver perfiles aprobados, métricas y evidencia.
7. Mantener trazabilidad completa desde la fuente hasta cada conclusión y publicación.

**Principio rector:** IA-LAB experimenta y demuestra; IA-ARE consume capacidades y perfiles aprobados. Ningún resultado experimental se convierte automáticamente en capacidad de producción.

## 2. Principios no negociables

- **CERO DEUDA / No Evidence = No Green:** no declarar terminado, válido o aprobado sin evidencia.
- **Reproducibilidad:** conservar hashes SHA-256, versiones, parámetros, condiciones, resultados crudos y método de evaluación.
- **Comparación justa:** misma batería, prompt, runtime y condiciones para A/B, salvo que la variable modificada sea precisamente el objeto del experimento.
- **Separación de fuentes:** IA-LAB no reemplaza ni absorbe los repositorios de producción `sicl-web`, `sicl-core` o `arki-recovery-engine`.
- **No alterar evidencia original:** baterías, resultados y documentos originales se preservan; toda normalización se guarda como derivado con linaje.
- **No sumar VRAM entre GPUs:** RTX 3060 12 GB y RTX A400 4 GB son dispositivos independientes. La planificación debe medir la memoria real de cada uno.
- **No publicar pesos ni secretos:** modelos, credenciales, claves, datos privados, logs locales y cachés quedan fuera de Git.
- **No inferir éxito por HTTP 200, exit code 0 o una interfaz:** la validación funcional requiere pruebas de extremo a extremo y evidencia del resultado.

## 3. Alcance funcional de IA-LAB

### 3.1 Registro de modelos y artefactos

- Catálogo de modelos con nombre exacto, familia, versión, licencia, formato, cuantización, tokenizer y plantilla de conversación.
- Registro de ubicación externa del artefacto y SHA-256; nunca almacenar pesos en Git.
- Estados separados: descargado, hash verificado, arquitectura inspeccionada, runtime compatible, inferencia validada, entrenamiento viable y evaluación formal completada.
- Registrar procedencia y condiciones de adquisición.

### 3.2 Gestor de runtimes

- Adaptadores para llama.cpp y Ollama, inicialmente; otros runtimes solo tras justificar y probar su integración.
- Inventario de endpoints, modelos cargados, versión del servidor, argumentos de arranque y salud.
- Separar parámetros por solicitud (temperature, top_p, top_k, max output tokens, etc.) de parámetros del servidor (context size, GPU layers, KV cache, flash attention, parallelism, MTP y similares).
- Los cambios que requieran reiniciar el servidor deben identificarse como tales; no simular que son cambios instantáneos por petición.

### 3.3 Laboratorio de calibración

- Comparación A/B de modelos, prompts y configuraciones.
- Modo controlado: sincronizar variables compatibles y cambiar una variable objetivo por experimento.
- Modo optimización: permitir configuraciones independientes, con límites y registro de cada ensayo.
- Baterías idénticas para comparaciones directas.
- Optimización multiobjetivo: calidad, precisión, latencia, tokens/s, VRAM, RAM, estabilidad y tasa de fallos.
- No optimizar velocidad sacrificando calidad sin declarar explícitamente ese trade-off.
- Guardar baseline, candidatos, resultados, parámetros y recomendación reproducible.

### 3.4 Evaluación y benchmark — absorción selectiva de ARE-EVAL

IA-LAB debe absorber el **motor genérico** de ARE-EVAL, evitando mantener dos plataformas de evaluación paralelas.

Componentes genéricos a centralizar:
- Orquestación de ejecuciones y colas.
- Adaptadores de modelos/endpoints.
- Control de presupuesto de tokens, contexto, tiempo y reintentos.
- Almacenamiento de experimentos y resultados.
- Captura de respuestas crudas, errores y telemetría.
- Validación de integridad y protocolo.
- Scoring engine configurable, métricas, análisis y reportes.
- Comparaciones, regresiones y reproducibilidad.

Componentes que permanecen como paquete de dominio ARE:
- Baterías ARE y sus versiones originales.
- Rubricas, dimensiones y criterios específicos de recuperación/ingeniería.
- Casos de conocimiento y tareas propias de ARE.
- Adaptador de integración con IA-ARE.
- Linaje de cada batería y cada resultado histórico.

**Batería de referencia identificada:** `ARE-EVALUACION-02-115-PREGUNTAS.json` (100 preguntas base + 15 preguntas adicionales, según la documentación revisada). Antes de declararla canónica en el repositorio, verificar archivo exacto, contenido, versión y SHA-256. No asumir equivalencia entre baterías de 100 y 115 preguntas.

Cada evaluación debe declarar:
- Identificador y objetivo.
- Modelo y artefacto exactos.
- Runtime y configuración.
- Batería, prompt y hashes.
- Contexto, presupuesto y parámetros.
- Hardware y asignación de dispositivo.
- Rubrica, evaluador y versión.
- Respuestas crudas, tiempos, consumo, errores y resultados derivados.

Estados de ejecución: `DRAFT`, `READY`, `RUNNING`, `PASS`, `FAIL`, `PARTIAL`, `INVALID`, `FROZEN`. Nunca convertir una ejecución parcial o inválida en aprobada.

### 3.5 Laboratorio de entrenamiento

- Registrar datasets, licencias, procedencia, preparación, splits, hashes y criterios de calidad.
- Distinguir entrenamiento completo, LoRA, QLoRA, fine-tuning supervisado y otras técnicas.
- Priorizar experimentos pequeños y reversibles antes de ampliar alcance.
- Validar compatibilidad real de arquitectura, librerías, versiones de Python, CUDA, drivers y runtime.
- Preflight obligatorio de VRAM, RAM, almacenamiento, duración y temperatura.
- Entrenamiento secuencial entre GPUs cuando sea técnicamente compatible: una ejecución por dispositivo y control explícito de exclusividad. No asumir entrenamiento simultáneo.
- No prometer que un modelo cabe o puede entrenarse por el tamaño del archivo descargado; realizar estimación y prueba controlada de memoria.
- Cada job debe registrar configuración, checkpoints, métricas, logs, interrupciones y reproducibilidad.

### 3.6 Laboratorio de memoria de largo plazo

La interfaz de IA-LAB debe permitir inspeccionar y controlar los parámetros reales del sistema de memoria existente. **No se debe inventar una nueva base de memoria ni duplicar el motor antes de identificar el componente canónico.**

Separar conceptualmente estas capacidades, aunque luego se integren mediante adaptadores:

1. **Memoria semántica / RAG:** indexación de documentos y código, fragmentación semántica, embeddings, recuperación, ranking y construcción del contexto.
2. **Memoria de trabajo persistente:** objetivo/anclas, decisiones, estado de sesión, detección de deriva conversacional y re-anclaje.
3. **Ledger de continuidad:** eventos persistentes, idempotencia, integridad, trazabilidad y paquetes de reanudación.

Línea de investigación documentada:
- VecRecall con `nomic-ai/nomic-embed-text-v1.5`, en CPU y con prefijos `search_query: ` y `search_document: `.
- La prueba exploratoria registrada obtuvo scores aproximados de 0.46–0.61 y recuperó fragmentos como `validate_semantic_graph` y `_stable_id`. Estos valores son evidencia histórica de una prueba, no un benchmark formal ni garantía de calidad general.
- La fragmentación semántica se apoyó en `analyze_python` de ARE.
- Se probaron embeddings previos con resultados pobres; conservar esa evidencia para comparación, no borrarla.

Pendientes antes de declarar memoria integrada:
- Auditar el módulo RAG creado en `are/reconciliation/memory.py`; verificar API real de VecRecall, persistencia, recuperación, seguridad de rutas y pruebas.
- Identificar la memoria de trabajo persistente ya existente y verificar esquema, métodos y pruebas. No asumir que las funciones descritas en scripts previos (`set_anchor`, `record_decision`, `detect_drift`, `build_anchored_context`) existen o funcionan hasta inspeccionarlas.
- Reconciliarla con el ledger de continuidad de ARE y con la memoria de SICL Core. Determinar fuente de verdad, propiedad de datos y adaptadores antes de integrar.
- Auditar los parámetros configurables reales y exponerlos en IA-LAB sin crear controles ficticios.
- Medir calidad de recuperación, precisión, recall, latencia, costo de contexto y deriva con un conjunto de pruebas versionado.
- Aplicar límites de contexto con tokenizer/modelo real; 16K y 32K son objetivos experimentales, no valores universales ni garantías.

### 3.7 Copiloto y herramientas

- Conectar el modelo mediante adaptadores y un bucle de agente controlado.
- Herramientas clasificadas por complejidad N0–N4:
  - N0: lectura e inspección elemental.
  - N1: consultas simples de repositorio y Git.
  - N2: análisis de procedencia, dependencias y relaciones.
  - N3: operaciones complejas que requieren validaciones y permisos reforzados.
  - N4: acciones no autorizadas para implementación automática hasta contar con controles y justificación.
- La lista de 16 herramientas N0/N1 generada en la conversación es una propuesta, no una implementación certificada.
- Los scripts previos de `tools.py` y `agent.py` contienen errores observados o no tienen validación funcional suficiente. No reutilizarlos como código aprobado sin auditoría, reconstrucción y pruebas.
- Seguridad por defecto: lectura solamente, raíces autorizadas, límites de tamaño/tiempo, validación de argumentos, aislamiento de procesos y registro de cada llamada.
- Toda herramienta que modifique archivos, ramas o sistema requiere permiso explícito, diff revisable y pruebas.

### 3.8 Integración bidireccional IA-LAB ↔ IA-ARE

Contrato objetivo:
- IA-ARE puede solicitar experimentos, benchmarks, calibraciones o evaluaciones.
- IA-LAB recibe la solicitud, valida el contrato, ejecuta el protocolo y devuelve estado, resultados, métricas y referencias a evidencia.
- IA-ARE consume únicamente perfiles/modelos/configuraciones aprobados y versionados.
- Los resultados exploratorios no se publican como perfiles de producción.

Endpoints propuestos para diseñar y versionar (no se afirma que existan):
- `/api/ai-lab/models`
- `/api/ai-lab/runtimes`
- `/api/ai-lab/calibration`
- `/api/ai-lab/benchmarks`
- `/api/ai-lab/training/jobs`
- `/api/ai-lab/evaluations`
- `/api/ai-lab/profiles`
- `/api/ai-lab/releases`

Definir autenticación, autorización, idempotencia, esquema, versionado, errores, estados, timeouts, cancelación y trazabilidad antes de implementar.

### 3.9 Evidencia, releases y gobernanza

- Manifiestos JSON y reportes Markdown por experimento.
- SHA-256 de entradas, artefactos, baterías, prompts y resultados.
- Separar hechos observados, métricas calculadas, juicios del evaluador, interpretaciones e incógnitas.
- Releases de perfiles solo con pruebas, evaluación reproducible, aprobación y compatibilidad documentada.
- Mantener fallos, parciales y anomalías visibles.
- Ningún resultado se declara certificado para decisiones arquitectónicas, geométricas o de alto impacto sin validación independiente específica.

---

## 4. Política de hardware conocida

| Dispositivo | Memoria | Política |
|---|---:|---|
| NVIDIA RTX 3060 | 12 GB | Dispositivo independiente; registrar VRAM real, modelo y capas cargadas |
| NVIDIA RTX A400 | 4 GB | Dispositivo independiente; límites estrictos y preflight de memoria |

- No sumar VRAM entre dispositivos.
- No asumir que el mismo modelo/configuración funciona en ambos.
- La inferencia histórica con Gemma Coder 12B en RTX 3060 y Gemma E2B en RTX A400 es una referencia de experimentos anteriores, no una certificación actual.
- El checkpoint oficial Gemma 4 E2B IT fue descargado en un directorio aislado según el registro compartido. Descarga completada no equivale a hash verificado, inferencia validada ni entrenamiento viable. Su tamaño registrado (~10.3 GB de descarga) exige evaluación de memoria y compatibilidad; no asumir que cabe en 4 GB ni que el entrenamiento cabe en 12 GB.

## 5. Fases del roadmap y puertas de salida

### F0 — Congelar el baseline y auditar el repositorio
**Objetivo:** convertir las ideas y los artefactos históricos en un inventario verificable.

- Inventariar ramas, commits, archivos, pruebas y estado actual de IA-LAB.
- Auditar las interfaces existentes de IA-LAB: páginas de laboratorio y calibración, pruebas, contratos y conexiones reales.
- Clasificar cada capacidad como existente y probada, existente parcialmente, solo UI, propuesta, fallida o desconocida.
- Registrar fuentes, hashes y restricciones de publicación.
- No copiar código de repositorios fuente sin procedencia.

**Salida:** inventario con evidencia y lista de brechas. No se avanza por suposición.

### F1 — Registro de modelos, runtimes y hardware
**Objetivo:** disponer de un inventario único y reproducible.

- Model Registry, Runtime Registry y Hardware Registry.
- Health checks, hashes, versiones, configuración y asignación de dispositivos.
- Validar el checkpoint Gemma 4 E2B IT y los modelos históricos, sin entrenar todavía.

**Salida:** modelos y runtimes identificados con estados de validación explícitos.

### F2 — Motor genérico de experimentos y ARE-EVAL
**Objetivo:** centralizar la ejecución y evaluación genéricas.

- Auditar e importar el harness ARE-EVAL por componentes.
- Resolver pruebas de seguridad y persistencia del almacén SQLite, incluidos casos de symlink.
- Versionar baterías, rúbricas, presupuestos, scoring y formatos de resultados.
- Preservar los resultados históricos y clasificar cada ejecución como válida, parcial o inválida.
- Mantener las baterías y reglas específicas ARE como paquete de dominio.

**Salida:** harness reproducible con regresión aprobada y linaje verificable.

### F3 — Calibración A/B
**Objetivo:** comparar y optimizar sin confundir variables.

- A/B de prompts, modelos y parámetros.
- Modos controlado y optimizado.
- Métricas de calidad y rendimiento.
- Baselines congelados y resultados repetibles.

**Salida:** informe A/B reproducible; ninguna recomendación basada solo en velocidad.

### F4 — Memoria de largo plazo
**Objetivo:** integrar la memoria existente, no reemplazarla.

- Identificar el motor canónico entre ARE ContinuityStore, memoria de SICL Core, memoria de trabajo y RAG.
- Definir arquitectura por capas y fuente de verdad.
- Auditar VecRecall + Nomic + `analyze_python`.
- Verificar persistencia, indexación incremental, recuperación, drift, anclas y continuidad.
- Exponer en IA-LAB exclusivamente parámetros respaldados por configuración/API real.

**Salida:** contrato de memoria, pruebas de recuperación/continuidad y controles verificables.

### F5 — Copiloto experimental y herramientas
**Objetivo:** dotar a los modelos de herramientas controladas.

- Auditar el código actual antes de reutilizarlo.
- Implementar N0/N1 con seguridad y pruebas.
- Integrar el agente con memoria y evaluación.
- Incorporar N2/N3 solo con casos de uso, permisos y controles definidos.

**Salida:** agente de solo lectura validado, con trazabilidad de cada herramienta.

### F6 — Entrenamiento y fine-tuning
**Objetivo:** habilitar entrenamiento solo donde la evidencia demuestre viabilidad.

- Validar dependencias y compatibilidad de arquitectura.
- Medir memoria pico y almacenamiento.
- Probar primero un job pequeño en cada GPU, de forma secuencial.
- Registrar dataset, checkpoints, métricas y recuperación ante fallo.
- No habilitar entrenamiento automático hasta superar preflight y pruebas de cancelación.

**Salida:** perfiles de entrenamiento viables y reproducibles por dispositivo/modelo.

### F7 — Integración bidireccional con IA-ARE
**Objetivo:** convertir IA-LAB en servicio experimental consumible por ARE.

- Diseñar y versionar contratos API.
- Implementar solicitudes y respuestas idempotentes.
- Integrar estados, cancelación, autorización y auditoría.
- Devolver perfiles aprobados y evidencia a IA-ARE.

**Salida:** prueba end-to-end IA-ARE → IA-LAB → IA-ARE con evidencia.

### F8 — Optimización y escalamiento controlado
**Objetivo:** mejorar calidad, costo y rendimiento con datos.

- Optimización multiobjetivo de parámetros.
- Comparaciones entre runtimes y configuraciones.
- Pruebas de regresión de calidad y rendimiento.
- Límites automáticos de recursos y recuperación de errores.

**Salida:** mejoras demostradas frente a baselines congelados.

### F9 — Releases de perfiles aprobados
**Objetivo:** publicar perfiles consumibles por IA-ARE.

- Versionado semántico de perfiles.
- Evidencia, compatibilidad, limitaciones y rollback.
- Aprobación explícita y registro de cambios.

**Salida:** catálogo de perfiles aprobados, no una lista informal de modelos favoritos.

### F10 — Operación y mejora continua
**Objetivo:** mantener el laboratorio confiable.

- Regresión periódica de harnesses, baterías y adaptadores.
- Detección de degradación de modelos/runtimes.
- Revalidación cuando cambien modelos, prompts, baterías o hardware.
- Archivo de experimentos y preservación de trazabilidad.

**Salida:** ciclo continuo con historial auditable y sin pérdida de evidencia.

---

## 6. Registro inicial de asuntos identificados

| Asunto | Estado al redactar este roadmap | Tratamiento |
|---|---|---|
| VecRecall + Nomic en CPU | PoC histórica reportada como satisfactoria; no certificación formal | Reproducir con batería y métricas |
| Fragmentación con `analyze_python` | Usada en PoC documentada | Auditar API y cobertura |
| `are/reconciliation/memory.py` | Archivo reportado como creado; funcionamiento no demostrado aquí | Inspeccionar, probar y corregir |
| `git_provenance.py` | Recuperación/copia reportada en log | Verificar contenido, origen, hash e imports |
| 16 herramientas N0/N1 | Propuesta y script generado; no aprobado | Rehacer sobre APIs reales y pruebas |
| `agent.py` | Script previo malformado; no válido como baseline | No reutilizar sin reconstrucción |
| Memoria persistente / drift | Se describieron anclas, decisiones y drift; implementación real por verificar | Auditar esquema y métodos |
| ARE ContinuityStore / SICL Core memory | Componentes existentes reportados en contextos distintos | Resolver fuente de verdad y adaptadores |
| ARE-EVAL harness | Componentes y pruebas históricas documentados | Inventario, recuperación y regresión |
| Test `test_sqlite_rejects_symlink_parent` | Fallo histórico; parche previo no aplicado por mismatch de bloque | Inspeccionar versión real y resolver con prueba adversarial |
| Contexto 16K/32K | Objetivo histórico, no límite universal | Presupuesto con tokenizer real |
| Gemma 4 E2B IT checkpoint | Descarga reportada como completada | Hash, arquitectura, runtime y memoria |
| UI IA-LAB / calibración | UI y pruebas frontend reportadas; conexión real al modelo no demostrada | Pruebas end-to-end |
| Entrenamiento secuencial en ambas GPUs | Decisión de diseño; viabilidad no demostrada | Preflight y prueba aislada por dispositivo |
| Integración bidireccional | Decisión de arquitectura; contrato no implementado | Diseñar API y validar flujo end-to-end |

## 7. Criterios de aceptación global

Un módulo o fase solo puede marcarse como completado cuando:
1. Existe implementación identificada por commit.
2. Hay pruebas automatizadas relevantes y resultados guardados.
3. Se verifican los casos adversariales y los fallos esperados.
4. La evidencia incluye versiones, hashes y condiciones.
5. No se rompe la separación de repositorios ni se altera evidencia original.
6. Los límites, riesgos y capacidades no probadas están declarados.
7. La integración con el módulo anterior y posterior tiene contrato y prueba.

## 8. Próximo orden de trabajo recomendado

1. F0: auditar el estado real de IA-LAB y de los artefactos IA-ARE/ARE-EVAL/memoria.
2. F1: cerrar inventarios de modelos, runtimes y hardware.
3. F2: consolidar el motor genérico ARE-EVAL y corregir regresiones antes de añadir funciones nuevas.
4. F4: resolver la arquitectura de memoria y su fuente de verdad.
5. F3: formalizar A/B y calibración sobre el harness común.
6. F5: reconstruir el Copiloto sobre herramientas seguras y verificadas.
7. F6: validar entrenamiento por GPU, sin asumir viabilidad.
8. F7–F10: integrar, publicar perfiles y operar con regresión.

Este orden prioriza cimientos y evidencia. No se debe construir un agente complejo sobre una memoria no auditada ni un laboratorio de entrenamiento sobre un harness que todavía no sea reproducible.

---

## 9. Historial de cambios

- **1.0.0 — 2026-12-08:** consolidación inicial de ideas de IA-LAB, IA-ARE, ARE-EVAL, calibración A/B, entrenamiento, memoria de largo plazo, Copiloto, hardware, gobernanza y fases de integración. Los estados reflejan lo reportado en conversaciones y documentos; requieren verificación en repositorios antes de declararse hechos actuales.
