# AI-LAB Charter

**Repositorio canónico:** `YvanCastilloQuezada/IA-LAB`  
**Rama principal:** `main`  
**Naturaleza:** Producto de software independiente  
**Alcance:** Aplicación integral, investigación, desarrollo, entrenamiento, calibración, ejecución, evaluación, memoria, benchmarking e integración controlada.

## 1. Propósito y mandato

IA-LAB es una plataforma de software autónoma para el ciclo de vida de sistemas de inteligencia artificial. No es únicamente un conjunto de scripts, un repositorio de datos ni un laboratorio auxiliar de ARKI.

**IA-LAB SÍ puede y debe alojar su propia aplicación y todo el código que pertenezca al producto**, incluido, sin limitarse a:

- Aplicación web, frontend y experiencia de usuario.
- Backend, APIs, servicios y lógica de negocio.
- Motores de ejecución, adaptadores y orquestación de runtimes.
- Inventario y gestión de modelos, artefactos y checkpoints.
- Preparación de datos, entrenamiento y fine-tuning cuando sean técnicamente viables.
- Motores y harnesses generales de evaluación.
- Memoria, recuperación, continuidad e indexación.
- Gestión de experimentos, campañas y regresiones.
- Benchmarks, medición, análisis, reportes y evidencia.
- Herramientas de administración, automatización y operación.
- Pruebas, documentación, infraestructura y despliegue propios.

No existe una prohibición general de alojar código ejecutable o código de producción. La inclusión de código está determinada por su pertenencia funcional a IA-LAB, sus contratos, calidad, seguridad, pruebas y trazabilidad.

## 2. Independencia del producto

IA-LAB mantiene repositorio, arquitectura, aplicación, servicios, ciclo de vida y gobierno propios. No es un submódulo ni debe depender para operar de:

- `sicl-web`
- `sicl-core`
- `arki-recovery-engine`
- Otros repositorios de producción de ARKI.

IA-LAB debe poder instalarse, configurarse, ejecutarse, probarse y evolucionar de manera autónoma. No se aceptan dependencias accidentales hacia rutas locales, servicios internos, bases de datos o módulos privados de esos repositorios.

La integración con IA-ARE es una capacidad explícita de interoperabilidad. IA-LAB puede entregar modelos, configuraciones y capacidades validadas mediante contratos y mecanismos controlados; esa integración no convierte a IA-ARE ni a ARKI en dependencias del núcleo de IA-LAB.

## 3. Política de absorción e integración de código

Todo código, componente, interfaz, servicio, herramienta o activo que pertenezca funcionalmente a IA-LAB debe migrarse, absorberse e integrarse en este repositorio canónico.

La migración debe ser completa respecto del alcance identificado, pero no indiscriminada. Se aplican estas reglas:

1. **Identificar:** localizar las fuentes y delimitar qué componentes pertenecen a IA-LAB.
2. **Clasificar:** separar código propio, código compartido reutilizable, código exclusivo de ARKI/IA-ARE, datos, artefactos y dependencias externas.
3. **Preservar procedencia:** registrar repositorio de origen, commit, ruta, fecha, licencia cuando corresponda y hashes de los archivos importados.
4. **Integrar:** adaptar estructura, contratos, configuración, dependencias y pruebas a la arquitectura independiente de IA-LAB.
5. **Eliminar dependencias accidentales:** reemplazar imports, rutas, servicios o supuestos heredados que obliguen a ejecutar otro repositorio.
6. **Verificar:** ejecutar pruebas unitarias, integración, regresión y verificaciones de funcionamiento aplicables.
7. **Cerrar con evidencia:** documentar archivos incorporados, exclusiones justificadas, cambios, resultados y limitaciones.

No se considera migrado un componente por copiar sus archivos o mostrar su pantalla. Debe estar integrado en la aplicación, con dependencias resueltas y pruebas apropiadas. No se deben descartar silenciosamente funcionalidades, historial de evidencia o resultados experimentales.

El código exclusivo de ARKI o IA-ARE no se incorpora como dependencia obligatoria. Los componentes genéricos que sean reutilizables pueden adaptarse, con procedencia y licencia verificadas, sin arrastrar acoplamientos del sistema de origen.

## 4. Módulos funcionales

IA-LAB se organiza en ocho módulos:

1. **MODEL LAB:** inventario, descubrimiento, descarga, registro, versiones, checkpoints, formatos, cuantizaciones, metadatos, licencias e integridad.
2. **TRAINING & FINE-TUNING LAB:** datasets, preparación, entrenamiento cuando sea viable, fine-tuning y evaluación posterior.
3. **GPU & RUNTIME OPTIMIZATION:** hardware, runtimes, distribución de cargas, capas GPU, contexto, batch, memoria, VRAM, latencia y rendimiento.
4. **EVALUATION ENGINE:** baterías, protocolos, harnesses, rúbricas, ejecuciones, validaciones y análisis generales reutilizables.
5. **MEMORY LAB:** memoria de largo plazo, recuperación, continuidad, indexación, almacenamiento y evaluación experimental.
6. **EXPERIMENT MANAGEMENT:** experimentos, campañas, comparaciones, parámetros, versiones, regresiones, trazabilidad y reproducibilidad.
7. **BENCHMARK & EVIDENCE:** calidad, latencia, throughput, tokens por segundo, recursos, resultados, informes y certificación verificable.
8. **IA-ARE INTEGRATION:** interoperabilidad controlada para entregar capacidades validadas a IA-ARE.

El Dashboard es la vista inicial de la aplicación y permite acceder a los ocho módulos. Las fases F0–F9 organizan la hoja de ruta; no son módulos adicionales.

## 5. Hoja de ruta F0–F9

- **F0:** fundación, gobierno, principios y controles.
- **F1:** arquitectura integral e infraestructura.
- **F2:** inventario y recuperación de componentes de evaluación.
- **F3:** Model Lab y gestión de checkpoints.
- **F4:** optimización de runtimes y GPU.
- **F5:** Evaluation Engine generalizado.
- **F6:** Memory Lab.
- **F7:** benchmark y evidencia.
- **F8:** integración controlada con IA-ARE.
- **F9:** operación, mantenimiento y evolución.

Una fase solo se declara completada con entregables, pruebas y evidencia verificable.

## 6. Controles no negociables

### 6.1 Evidencia antes de conclusiones

**No Evidence = No Green.** Ninguna capacidad, comparación, ranking o certificación se considera aprobada sin evidencia trazable. Una interfaz, etiqueta, respuesta HTTP 200 o proceso terminado no demuestra por sí solo que una función opere correctamente.

### 6.2 Reproducibilidad

Cada experimento formal registra, según corresponda:

- Identificador, objetivo, hipótesis y criterios de aceptación.
- Modelo, artefacto exacto, versión y SHA-256.
- Runtime, versión, configuración y entorno.
- Hardware, sistema operativo, drivers y uso real de recursos.
- Dataset/batería, versión y SHA-256.
- Prompt, plantilla, parámetros, semillas y concurrencia.
- Resultados originales, errores, tiempos y unidades.
- Método de puntuación, versión del evaluador y métricas derivadas.

### 6.3 Comparación controlada

En comparaciones A/B se mantienen constantes las variables ajenas al factor estudiado. Si cambian batería, prompt, cuantización, contexto, runtime o configuración, la variación debe declararse. Una comparación no controlada no puede presentarse como head-to-head equivalente.

### 6.4 Transparencia de fallos

Las ejecuciones fallidas, parciales, inválidas, interrumpidas o agotadas por límites se conservan y clasifican. No se descartan resultados incómodos ni se convierten mediciones ausentes en cero.

### 6.5 Integridad y linaje

Los originales se preservan. Toda normalización, corrección o transformación genera un artefacto derivado con linaje explícito. No se sobrescriben baterías ni evidencia original.

### 6.6 Seguridad

No versionar credenciales, tokens, claves privadas, secretos, datos personales sin autorización, archivos de entorno ni pesos de modelos de gran tamaño. Los artefactos externos deben tener referencias, hashes, licencias y metadatos de adquisición.

### 6.7 Calidad del software

El código de aplicación y producción propio de IA-LAB debe tener contratos claros, configuración reproducible, manejo de errores, controles de seguridad, pruebas unitarias e integración, y regresión proporcional al riesgo. El despliegue no exime de estos controles.

## 7. Estados de evidencia

Usar estados explícitos:

- `DRAFT`: propuesta o configuración incompleta.
- `READY`: entradas y preflight documentados.
- `RUNNING`: ejecución en curso.
- `PASS`: protocolo completo y criterios de validación aprobados.
- `FAIL`: falló el protocolo o los criterios.
- `PARTIAL`: evidencia insuficiente para completar la cobertura.
- `INVALID`: ejecución o comparación incumplió el protocolo.
- `FROZEN`: paquete de evidencia cerrado frente a modificaciones silenciosas.

Nunca inferir `PASS` por ausencia de errores. Toda transición requiere evidencia.

## 8. Arquitectura y organización

El repositorio puede contener la aplicación integral y sus componentes. La estructura objetivo contempla:

- `client/`: interfaz web y experiencia de usuario.
- `server/`: APIs, servicios y lógica de aplicación.
- `runtime/`: motores, adaptadores y configuración de ejecución.
- `inventory/`: modelos, runtimes y hardware.
- `training/`: preparación y ejecución de entrenamiento/fine-tuning.
- `evaluation/`: baterías, rúbricas, harnesses y validación.
- `memory/`: memoria, recuperación y continuidad.
- `experiments/`: campañas, manifiestos y trazabilidad.
- `benchmarks/`: medición de rendimiento y recursos.
- `datasets/`: esquemas, manifiestos y referencias a datos.
- `results/`: resultados, reportes y evidencias.
- `scripts/`: operaciones reproducibles.
- `tests/`: pruebas unitarias, integración y regresión.
- `docs/`: arquitectura, contratos, decisiones y manuales.

Esta estructura es un contrato de evolución, no una afirmación de que todos los componentes ya estén implementados. El estado real se determina inspeccionando el código y ejecutando pruebas.

## 9. Política de cambios y releases

- Trabajar mediante ramas y Pull Requests acotados y revisables.
- No usar staging amplio en árboles de trabajo mixtos.
- No modificar ni eliminar evidencia para mejorar artificialmente resultados.
- Preservar baterías, baselines y procedencia.
- Exigir regresión para cambios en motores, servicios, contratos, harnesses y scoring.
- Registrar cambios materiales de protocolo y arquitectura.
- No declarar una migración, módulo, fase o release terminado sin inventario y evidencia de aceptación.

## 10. Exclusiones y límites de seguridad

Este Charter **no excluye el código de aplicación ni el código de producción propio de IA-LAB**. Las restricciones se limitan a prácticas y activos que no deben incorporarse sin autorización o control:

- No modificar repositorios externos como efecto colateral de ejecutar IA-LAB.
- No almacenar pesos grandes en Git; gestionar artefactos mediante almacenamiento y referencias verificables.
- No incorporar secretos ni datos sensibles sin autorización.
- No certificar modelos para decisiones arquitectónicas, geométricas, legales o de seguridad de alto impacto sin validación independiente y controles específicos.
- No tratar una salida generada por IA como verdad verificada sin validación independiente.

## 11. Definición de terminado

Una funcionalidad de aplicación está terminada cuando su implementación, contratos, dependencias, pruebas, integración y evidencia de funcionamiento están disponibles. Una migración está terminada cuando todos los componentes IA-LAB identificados tienen disposición documentada y los componentes aceptados están integrados y verificados.

Un experimento formal está terminado solo cuando manifiesto, hashes, logs, salidas originales, validaciones, métricas e informe son trazables entre sí. Si falta un elemento obligatorio, el estado será `PARTIAL` o `INVALID`, nunca `PASS`.

**Mandato final:** IA-LAB es dueño de su propia aplicación y de todo su código. Todo componente que pertenezca a IA-LAB debe converger en este repositorio canónico, integrado, probado y gobernado como parte de un producto independiente.
