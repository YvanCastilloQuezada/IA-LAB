# 00 — PROJECT DIRECTOR
## Documento rector de producto, alcance y dirección técnica

**Estado:** línea base de producto acordada; implementación en evolución  
**Repositorio de trabajo actual:** `YvanCastilloQuezada/IA-LAB`  
**Estrategia:** continuar sobre el código avanzado existente. No crear un repositorio paralelo ni reescribir el Project Director en esta etapa.  
**Independencia futura:** Project Director deberá poder funcionar como software autónomo; su separación física del repositorio IA-LAB se realizará posteriormente, mediante una migración controlada y verificada.

---

## 1. Definición del producto

Project Director es un sistema de dirección y gestión integral de la producción de software. Su función es actuar como el gerente de obra de un proyecto de software: recibe una necesidad, analiza su viabilidad, formula una propuesta, planifica el trabajo, organiza especialistas, dirige la ejecución, inspecciona resultados, controla desviaciones, propone recuperaciones y conduce el producto hasta su entrega y aceptación.

**No es simplemente un chatbot, un catálogo de agentes, un panel de GPU ni un gestor de tareas.** Es el sistema que gobierna el proceso completo de producción de software, con autoridad delimitada, trazabilidad y evidencia verificable.

Debe atender dos escenarios principales:

1. **Crear software nuevo** a partir de una necesidad u oportunidad.
2. **Intervenir software existente** para comprenderlo, recuperarlo, repararlo, remodelarlo, renovarlo, reconstruirlo, optimizarlo o ampliarlo.

## 2. Estrategia de repositorio e independencia

Se adopta la siguiente decisión operativa:

- El desarrollo continúa en el repositorio actual `IA-LAB`, aprovechando el código avanzado de Project Director.
- No se crea ahora un segundo repositorio ni se duplica la implementación.
- No se realiza una reescritura general por motivos de organización o nomenclatura.
- Se preservan las ramas, PR, commits, pruebas y cambios locales existentes.
- La arquitectura interna debe mantener límites claros para que Project Director pueda independizarse en el futuro.
- La futura extracción debe conservar historia, contratos, pruebas, procedencia y comportamiento verificado.
- La integración futura con IA-LAB no debe convertirse en una dependencia funcional obligatoria del Project Director autónomo.

**Importante:** independencia arquitectónica y separación física del repositorio son decisiones distintas. La primera se diseña desde ahora; la segunda se ejecuta cuando el producto esté suficientemente consolidado.

## 3. El Copiloto: puerta de entrada y acompañamiento

El Copiloto es la puerta de entrada del propietario a todo Project Director y lo acompaña durante su ciclo de vida completo.

No es un producto ajeno al Project Director ni un sistema paralelo. Tampoco es el gerente que gobierna la producción: es la interfaz inteligente de comunicación, consulta y acompañamiento del propietario.

Responsabilidades:

- Recibir y ayudar a precisar las necesidades del propietario.
- Explicar diagnósticos, propuestas, riesgos, avances y resultados.
- Facilitar investigación, análisis y consultas a especialistas.
- Comparar alternativas y preparar recomendaciones.
- Mostrar estado del proyecto, hitos, bloqueos, evidencias y decisiones pendientes.
- Preparar solicitudes de aprobación y explicar sus consecuencias.
- Acompañar la revisión de entregables y la aceptación.

Límites:

- No aprueba en nombre del propietario.
- No cambia unilateralmente el alcance aprobado.
- No sustituye al Project Director como gerente de producción.
- No ejecuta herramientas ni modifica recursos fuera de las autorizaciones del sistema.
- No realiza la inspección independiente de su propio trabajo ni certifica por sí solo la aceptación.

## 4. Autoridad y responsabilidades

| Actor | Responsabilidad |
|---|---|
| Propietario | Define la necesidad; aprueba el proyecto inicial, alcance, cambios materiales y aceptación final. |
| Project Director | Formula, planifica, organiza, asigna, dirige, controla, inspecciona mediante QA independiente, propone recuperación y gestiona la entrega. |
| Copiloto | Puerta de entrada y acompañamiento inteligente del propietario durante todo el proceso. |
| Agentes especialistas | Analizan y ejecutan trabajos delimitados mediante contratos, permisos y criterios de aceptación. |
| QA independiente | Inspecciona el resultado de un ejecutor distinto y registra evidencia verificable. |

El Project Director no puede aprobar por el propietario, aceptar su propio trabajo, sustituir al QA independiente ni alterar unilateralmente decisiones de control.

## 5. Dos modalidades de proyecto

### 5.1 GREENFIELD — creación de software nuevo

Se parte de una necesidad, problema u oportunidad.

Proceso general:

1. Recepción de la necesidad.
2. Análisis del problema y de los usuarios.
3. Investigación de mercado, demanda, competencia y alternativas.
4. Evaluación de aceptación, experiencia de usuario y adopción.
5. Factibilidad técnica, operativa, económica, financiera, legal y de seguridad.
6. Consulta y contraste de especialistas.
7. Formulación del Proyecto Inicial.
8. Decisión del propietario.
9. Planificación y WBS.
10. Asignación de especialistas y recursos.
11. Ejecución, inspección, recuperación y replanificación.
12. Release, entrega y aceptación.

### 5.2 BROWNFIELD — intervención de software existente

Se parte de un software, repositorio o conjunto de artefactos preexistentes. Puede estar activo, incompleto, abandonado, deteriorado, desactualizado, sin documentación o parcialmente operativo.

El Project Director debe comprender qué existe y para qué sirve antes de proponer cambios.

Modalidades de intervención:

| Modalidad | Objetivo |
|---|---|
| **RESCUE — Rescate** | Recuperar software abandonado, incompleto, inaccesible o no operativo. |
| **REPAIR — Reparación** | Corregir defectos, fallos y vulnerabilidades. |
| **REMODEL — Remodelación** | Modificar funcionalidades, flujos, interfaz y experiencia de usuario. |
| **RENEW — Renovación** | Actualizar tecnologías, dependencias, infraestructura y arquitectura obsoletas. |
| **REBUILD — Reconstrucción** | Rehacer componentes o el sistema cuando la estructura existente no sea viable. |
| **OPTIMIZE_EXPAND — Optimización y expansión** | Mejorar rendimiento, costos, escalabilidad, seguridad, capacidades y alcance comercial. |

Un proyecto puede combinar varias modalidades. No se debe forzar una clasificación única cuando el diagnóstico demuestra que se necesitan intervenciones distintas.

## 6. Método obligatorio para software existente

El Project Director no debe comenzar modificando el código recibido.

### Etapa 1 — Recepción y preservación

- Registrar procedencia, titularidad, permisos, alcance y restricciones.
- Inventariar repositorios, ramas, commits, archivos, documentación, bases de datos y artefactos.
- Preservar una copia original o snapshot verificable.
- Calcular hashes cuando corresponda.
- Identificar cambios locales, archivos no rastreados y modificaciones sin commit.
- Trabajar sobre una copia, rama o workspace aislado.

### Etapa 2 — Ingeniería inversa y comprensión

- Identificar lenguajes, frameworks, dependencias y runtimes.
- Reconstruir módulos, servicios, APIs, bases de datos e integraciones.
- Comprender el propósito y las funcionalidades reales.
- Identificar cómo se instala, configura, ejecuta, prueba y despliega.
- Determinar qué funciona, qué no funciona y qué no se pudo comprobar.
- Registrar incógnitas y supuestos explícitamente.

### Etapa 3 — Diagnóstico multidisciplinario

Los especialistas pertinentes realizan evaluaciones independientes. Entre las disciplinas posibles:

- Arquitectura de software.
- Backend, frontend y APIs.
- Bases de datos e integración.
- Seguridad y privacidad.
- QA y pruebas.
- DevOps, infraestructura y operación.
- UX/UI, accesibilidad y adopción.
- Producto y priorización funcional.
- Marketing, mercado, competencia y posicionamiento.
- Modelo de negocio, monetización y viabilidad económica.

Cada opinión debe contener hallazgos, evidencia, supuestos, confianza, riesgos, esfuerzo estimado y recomendaciones. Las discrepancias entre especialistas se registran; no se fuerza un consenso artificial.

### Etapa 4 — Estado actual AS-IS

El diagnóstico debe establecer lo que realmente existe:

- Arquitectura y estructura.
- Funcionalidades y comportamiento.
- Estado de construcción y pruebas.
- Rendimiento y escalabilidad.
- Seguridad y privacidad.
- Mantenibilidad y deuda técnica.
- Experiencia de usuario.
- Situación de mercado y negocio cuando sea pertinente.
- Riesgos, limitaciones y componentes irrecuperables.

### Etapa 5 — Estado objetivo TO-BE

Se formula la propuesta de intervención:

- Arquitectura objetivo.
- Funcionalidades que se conservan, modifican, eliminan o incorporan.
- Modernización y optimización técnica.
- Mejoras de experiencia de usuario.
- Oportunidades de mercado y negocio.
- Alternativas de intervención.
- Costos, esfuerzo, beneficios, riesgos y dependencias estimados.
- Criterios verificables de aceptación.

### Etapa 6 — Decisión del propietario

El Project Director presenta el expediente de diagnóstico y alternativas. El propietario puede aprobar, solicitar cambios, autorizar un piloto, postergar o rechazar.

No se ejecutan cambios materiales sin la autorización correspondiente.

### Etapa 7 — Ejecución y verificación

El trabajo aprobado se convierte en WBS, paquetes, dependencias, hitos, contratos, recursos y criterios de aceptación. La inspección es independiente y compara resultados con la línea base y los objetivos aprobados.

## 7. Tres estados que nunca deben confundirse

- **AS-IS:** estado actual observado y respaldado por diagnóstico y evidencia.
- **TO-BE:** estado objetivo propuesto; puede ser una propuesta o un objetivo aprobado, pero todavía no es un resultado.
- **OPTIMIZED:** estado realmente conseguido después de implementar y verificar las mejoras.

No se declara OPTIMIZED por una recomendación, una compilación satisfactoria o una afirmación del agente ejecutor. Requiere resultados medidos y evidencia de inspección. Los objetivos no implementados permanecen pendientes.

## 8. Formulación y prefactibilidad — Fase 0

Antes de autorizar la producción, el Project Director debe analizar proporcionalmente:

- Necesidad, problema y población/usuarios objetivo.
- Mercado, segmentos, demanda, competencia y sustitutos.
- Tendencias, barreras, canales y comercialización.
- Aceptación, UX, accesibilidad, confianza y resistencia al cambio.
- Factibilidad técnica y operativa.
- Factibilidad económica y financiera: costos, ingresos, monetización, precios, márgenes, punto de equilibrio y escenarios.
- Riesgos legales, de seguridad, privacidad y operación.
- Opiniones independientes de especialistas, evidencia, supuestos y contradicciones.

Entregable: **Expediente de Prefactibilidad / Proyecto Inicial**, con alternativas y recomendación razonada.

No se inventan cifras. Si falta evidencia, se declara la incertidumbre y se proponen entrevistas, encuestas, prototipos, pilotos o pruebas comerciales. La profundidad del estudio debe ser proporcional a inversión, riesgo, complejidad e incertidumbre.

## 9. Ciclo de producción completo

### Fase 0 — Intake, Prefactibilidad y Formulación
Necesidad, investigación, viabilidad, especialistas y Proyecto Inicial.

### Fase 1 — Project Planning Engine
Disciplinas, entregables, WBS, paquetes, dependencias, hitos, cronograma, estimaciones, recursos, riesgos y aceptación.

### Fase 2 — Agent Team Scheduler
Selección selectiva de especialistas, modelos, runtimes, CPU/GPU, contexto, permisos, contratos, leases y límites de consumo.

### Fase 3 — Execution & Context Assembly
Contexto pertinente, workspace controlado, ejecución, checkpoints y reanudación.

### Fase 4 — Independent Inspection & Evidence Ledger
QA independiente, criterios de aceptación, evidencia vinculada a artefactos y versiones, hashes y resultados reproducibles.

### Fase 5 — Recovery, Replanning & Human Cockpit
Control de avance, ruta crítica, bloqueos, desviaciones, recursos, diagnóstico y propuestas de recuperación. Cambios materiales requieren aprobación humana.

### Fase 6 — Release & Delivery
Versión entregable, pruebas, documentación, riesgos residuales, instrucciones y rollback.

### Fase 7 — Owner Acceptance & Closure
Aceptación o rechazo del propietario, cierre y lecciones aprendidas.

## 10. Inteligencia artificial transversal

La IA es una capacidad transversal del Project Director, no un chatbot aislado ni una autoridad autónoma.

Puede apoyar:

1. Investigación y análisis de mercado.
2. Formulación y factibilidad.
3. Planificación y estimaciones.
4. Trabajo de especialistas.
5. Ejecución de tareas.
6. Ensamblaje de contexto y recuperación de memoria.
7. Análisis de inspección y QA independiente.
8. Diagnóstico de desviaciones y recuperación.

Cada invocación debe ser trazable al proyecto, tarea, rol, contrato, modelo y versión, runtime, configuración, contexto, recurso asignado y consumo.

La selección de modelos debe basarse en evaluación reproducible. El entrenamiento o fine-tuning requiere objetivo, datos autorizados, presupuesto y evaluación antes/después.

Las GPU y CPU se asignan como recursos identificables e independientes. No se debe sumar VRAM ni asumir ejecución multi-GPU sin soporte y medición explícitos.

## 11. Arquitectura de gobierno y seguridad

Separar:

**Plano de control:** alcance aprobado, decisiones, WBS, contratos, permisos, asignaciones, criterios de aceptación y cambios autorizados.

**Plano de ejecución:** código, análisis, pruebas, artefactos y resultados de agentes.

El plano de ejecución no puede autoaprobar ni modificar el plano de control.

Principios:

- Autorización fail-closed.
- Mínimo privilegio.
- Allowlist de herramientas.
- Identidad, rol, scope y lease verificados en runtime.
- Workspace acotado y protegido contra traversal y symlinks.
- Sin acceso arbitrario al filesystem del host.
- QA distinto del ejecutor.
- Límites de recursos y parada ante anomalías.
- Auditoría de acciones y decisiones.
- Evidencia asociada a artefacto, versión/hash, método, ejecutor e inspector.

La memoria y RAG son auxiliares. Las decisiones aprobadas, WBS vigente, contratos y evidencia verificada son autoritativos.

## 12. Capacidades y módulos del producto

Los módulos lógicos previstos son:

- Owner Interaction / Copilot.
- Project Intake & Formulation.
- Market & Research Intelligence.
- Project Planning Engine.
- Agent Team Scheduler.
- Team Runtime.
- Model & Runtime Management.
- Resource / GPU / CPU Management.
- Execution & Context Assembly.
- Workspace Gateway.
- Memory & Retrieval.
- Independent Inspection & QA.
- Evidence Ledger.
- Project Control & Recovery.
- Human Project Cockpit.
- Release & Delivery.
- Owner Acceptance & Closure.

La implementación puede comenzar como monolito modular. No se justifica fragmentar prematuramente en microservicios.

## 13. Estado técnico conocido del código existente

La siguiente información procede de trabajo e inspecciones previas y debe revalidarse contra los HEAD, ramas y archivos actuales antes de tomar decisiones de migración o consolidación.

Se han identificado componentes de Project Director en el repositorio IA-LAB:

- `project_director_team.py`: perfiles de especialistas, fases, tipos de recursos y contratos.
- `project_director_store.py`: almacenamiento SQLite, contratos de tareas, leases y eventos de scheduler.
- `project_director_context.py`: ensamblaje determinista de contexto acotado.
- `project_director_memory.py` y/o `project_memory.py`: recuperación de memoria de proyecto.
- `project_director_gateway.py`: validación de identidad, rol, contrato, lease, herramientas y scopes.
- `project_director_workspace.py`, handlers y seguridad: operaciones de workspace acotadas.
- Pruebas Gateway/Workspace: autorización, scope, traversal, symlinks, leases, auditoría y escrituras atómicas.

También se han identificado líneas de trabajo mediante PR abiertos y ramas de Project Director, incluyendo Team Runtime, scheduler persistente, gobierno y ensamblaje de contexto. La existencia de una rama o PR no demuestra por sí sola que esté integrada, que pase las pruebas actuales o que sus cambios sean acumulativos.

**No fusionar ni descartar ramas por su número de PR.** Antes de consolidar hay que comparar bases, ancestros, commits, archivos, dependencias, conflictos, pruebas y cambios locales. La secuencia de integración se decide por evidencia técnica.

## 14. Principios de implementación

1. Aprovechar código existente probado antes de desarrollar sustitutos.
2. No duplicar módulos equivalentes.
3. No migrar código sin revisar contenido, dependencias, pruebas y procedencia.
4. Preservar ramas y cambios locales.
5. Evitar operaciones Git destructivas.
6. No afirmar PASS sin evidencia.
7. No confundir pruebas unitarias con aceptación E2E.
8. No habilitar agentes sobre filesystem real antes de cerrar controles de seguridad y aislamiento.
9. Preferir migraciones aditivas y transaccionales.
10. Mantener IA-LAB fuera de las dependencias internas del dominio Project Director.
11. Medir antes de optimizar y comparar en condiciones reproducibles.
12. Documentar decisiones de arquitectura y cambios materiales.

## 15. Hoja de ruta de implementación

Orden de trabajo propuesto, sujeto al inventario real y a dependencias:

1. **Baseline e inventario:** verificar ramas, PR, commits, archivos, cambios locales, pruebas y estado de ejecución.
2. **Consolidación segura:** identificar la línea de desarrollo acumulativa y resolver duplicidades sin perder trabajo.
3. **Gobierno y dominio:** cerrar invariantes, decisiones, estados, contratos, permisos y auditoría.
4. **Project Intake y Copilot:** habilitar entrada del propietario y formulación del proyecto.
5. **Fase 0 real:** prefactibilidad, investigación, especialistas y expediente inicial.
6. **Planning Engine:** WBS, dependencias, estimaciones, cronograma y criterios de aceptación.
7. **Scheduler y Runtime:** asignación controlada de agentes, modelos y recursos.
8. **Execution y Workspace:** ejecución acotada, contexto, checkpoints y reanudación.
9. **QA y Evidence Ledger:** inspección independiente y evidencia verificable.
10. **Recovery y Cockpit:** control de producción y reprogramación.
11. **Release y Acceptance:** entrega y cierre.
12. **Hardening:** seguridad, backups, observabilidad, rendimiento y operación.
13. **Independización futura:** extracción desde IA-LAB cuando los criterios de autonomía estén satisfechos.

## 16. Criterios para considerar Project Director autónomo

- Puede instalarse y ejecutarse sin servicios de IA-LAB.
- Tiene configuración, persistencia, migraciones y backups propios.
- Tiene API y UI propias.
- Copiloto funciona como entrada y acompañamiento dentro de Project Director.
- Tiene gobierno, identidad, autorización y auditoría propios.
- Gestiona proyectos GREENFIELD y BROWNFIELD.
- Puede formular, planificar, ejecutar, inspeccionar y entregar.
- Tiene pruebas automatizadas y criterios de aceptación reproducibles.
- Sus integraciones externas están detrás de interfaces/adaptadores.
- La extracción preserva historia, pruebas, contratos y procedencia.

## 17. Decisiones pendientes de evidencia

No deben considerarse resueltas hasta verificarlas:

- Qué ramas y PR representan el estado acumulativo más completo.
- Qué funcionalidades están integradas en cada rama y cuáles solo existen en ramas aisladas.
- Estado actual de la suite completa y de las regresiones.
- Estado real de seguridad del Workspace Gateway y del aislamiento de ejecución.
- Qué partes del Copiloto ya existen y cuáles faltan.
- Qué capacidades de Fase 0 están implementadas, probadas o solo documentadas.
- Qué estructura de frontend y backend debe conservarse.
- Qué módulos pueden extraerse sin introducir dependencias de IA-LAB.

## 18. Regla rectora

**Project Director debe comportarse como un gerente de producción de software, no como un generador de código.**

Debe saber crear, rescatar, reparar, remodelar, renovar, reconstruir, optimizar y ampliar software; diagnosticar antes de intervenir; contrastar especialistas; presentar AS-IS y TO-BE; ejecutar únicamente lo aprobado; y demostrar con evidencia el estado realmente conseguido.

El propietario conserva las decisiones de autoridad. El Project Director dirige la producción. El Copiloto acompaña al propietario. Los especialistas ejecutan. El QA independiente verifica.

---

**Fin del documento rector 00 — Project Director.**
