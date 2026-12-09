# IA-LAB — Laboratorio Central de Inteligencia Artificial

**IA-LAB es un producto de software independiente.** Su repositorio canónico es [YvanCastilloQuezada/IA-LAB](https://github.com/YvanCastilloQuezada/IA-LAB).

IA-LAB no es solamente un conjunto de scripts de evaluación ni un laboratorio auxiliar de ARKI. Es una plataforma integral para investigar, desarrollar, entrenar, calibrar, ejecutar, evaluar, comparar y certificar modelos y capacidades de inteligencia artificial. Incluye su propia aplicación, interfaz, backend, servicios, motores, almacenamiento, herramientas y APIs.

## 1. Misión

Construir y operar un entorno autónomo, reproducible y basado en evidencia para todo el ciclo de vida experimental y operativo de sistemas de IA: desde la gestión de modelos y runtimes hasta el entrenamiento, la evaluación, la memoria, la optimización y la entrega controlada de capacidades.

IA-LAB puede desarrollar y alojar código de aplicación y servicios propios. No existe una prohibición de alojar software ejecutable o componentes de producción dentro de este repositorio. La condición es que dichos componentes pertenezcan a IA-LAB, tengan responsabilidades definidas, pruebas, trazabilidad y controles de calidad.

## 2. Independencia y límites

IA-LAB mantiene identidad, arquitectura, ciclo de vida y repositorio propios. No es un submódulo ni una dependencia de:

- `sicl-web`
- `sicl-core`
- `arki-recovery-engine`
- Otros repositorios de producción de ARKI.

La integración con IA-ARE es una capacidad explícita de interoperabilidad controlada. No convierte a IA-LAB en dependiente de IA-ARE ni de ARKI. IA-LAB debe poder instalarse, ejecutarse, probarse y evolucionar de manera autónoma.

Cuando se reutilice código procedente de otros repositorios, se debe registrar su origen, commit, rutas, licencia cuando corresponda y hashes. El código debe adaptarse a los contratos y arquitectura propios de IA-LAB; no se deben conservar dependencias accidentales hacia el repositorio de origen.

## 3. Los ocho módulos funcionales

### 1. MODEL LAB
Inventario y ciclo de vida de modelos: descubrimiento, descarga, registro, versiones, checkpoints, formatos, cuantizaciones, metadatos, licencias y verificación de integridad.

### 2. TRAINING & FINE-TUNING LAB
Preparación de datasets, entrenamiento cuando el hardware y el modelo lo permitan, fine-tuning, post-training, configuración de ejecuciones y evaluación posterior.

### 3. GPU & RUNTIME OPTIMIZATION
Inventario de hardware, selección y configuración de runtimes, distribución de cargas, capas GPU, contexto, batch, memoria, VRAM, latencia y rendimiento. Las mediciones deben reflejar el hardware y la configuración realmente utilizados.

### 4. EVALUATION ENGINE
Motor general de evaluación para baterías, protocolos, harnesses, rúbricas, ejecuciones, validaciones y análisis. Debe reutilizar componentes generales de evaluación sin absorber ni alterar silenciosamente protocolos especializados de IA-ARE.

### 5. MEMORY LAB
Investigación, configuración y evaluación de memoria de largo plazo, recuperación, continuidad, indexación y estrategias de almacenamiento. Toda mejora debe medirse con experimentos reproducibles.

### 6. EXPERIMENT MANAGEMENT
Gestión del ciclo de vida de experimentos, campañas, comparaciones A/B, parámetros, datasets, ejecuciones, regresiones, versiones, trazabilidad y reproducibilidad.

### 7. BENCHMARK & EVIDENCE
Medición de calidad, latencia, throughput, tokens por segundo, consumo de recursos y memoria; almacenamiento de resultados, evidencias, informes y certificaciones verificables.

### 8. IA-ARE INTEGRATION
Interfaz controlada para publicar y entregar a IA-ARE modelos, configuraciones y capacidades que hayan superado los criterios de validación establecidos. La integración no transfiere la propiedad ni el control de IA-LAB.

## 4. Dashboard y experiencia de aplicación

El Dashboard es la vista inicial de IA-LAB. Debe mostrar el estado real del laboratorio y permitir acceder a los ocho módulos. Debe presentar, con procedencia verificable:

- Estado de módulos y servicios.
- Fase actual de la hoja de ruta.
- Modelos disponibles y sus artefactos.
- Runtimes y hardware detectados.
- Experimentos activos y recientes.
- Evaluaciones, benchmarks y resultados.
- Evidencias, fallos, advertencias y certificaciones.

No se deben mostrar indicadores ficticios, estados inferidos ni resultados no medidos. Una función todavía no implementada debe identificarse como pendiente, no simularse como operativa.

## 5. Hoja de ruta F0–F9

Las fases organizan la evolución del producto; no son módulos de navegación independientes.

| Fase | Alcance |
|---|---|
| **F0** | Fundación, gobierno, principios y controles |
| **F1** | Arquitectura integral e infraestructura |
| **F2** | Inventario y recuperación de componentes de evaluación |
| **F3** | Model Lab y gestión de checkpoints |
| **F4** | Optimización de runtimes y GPU |
| **F5** | Evaluation Engine generalizado |
| **F6** | Memory Lab |
| **F7** | Benchmark y evidencia |
| **F8** | Integración controlada con IA-ARE |
| **F9** | Operación, mantenimiento y evolución del laboratorio |

El estado de cada fase debe acreditarse con entregables, pruebas y evidencia. No se declara una fase completada únicamente por tener documentación o una interfaz visual.

## 6. Principios técnicos y de evidencia

- **No Evidence = No Green:** no declarar una capacidad como aprobada sin evidencia verificable.
- **Reproducibilidad:** registrar versiones, hashes, parámetros, hardware, runtimes, datasets, prompts, resultados y condiciones de ejecución.
- **Comparación controlada:** mantener constantes las variables no estudiadas en una comparación A/B.
- **Integridad:** conservar los resultados originales; las correcciones y transformaciones deben generar nuevos artefactos con linaje explícito.
- **Transparencia:** fallos, ejecuciones parciales, resultados inválidos y datos faltantes deben permanecer visibles.
- **Seguridad:** no versionar credenciales, tokens, claves privadas, datos sensibles no autorizados ni pesos de modelos de gran tamaño.
- **Autonomía:** las funciones centrales del producto no deben depender de rutas locales ni servicios internos de otros repositorios.
- **Pruebas:** cambios en motores, servicios, contratos y harnesses deben acompañarse de pruebas de regresión apropiadas.

## 7. Arquitectura del repositorio

La estructura debe evolucionar para alojar la aplicación completa y sus componentes:

- `client/` — interfaz web y experiencia de usuario.
- `server/` — API, servicios y lógica de aplicación.
- `runtime/` — adaptadores y configuración de motores de inferencia.
- `inventory/` — modelos, runtimes y hardware.
- `training/` — preparación y ejecución de entrenamiento y fine-tuning.
- `evaluation/` — baterías, rúbricas, harnesses y certificación.
- `memory/` — memoria, recuperación y continuidad.
- `experiments/` — campañas, manifiestos y trazabilidad.
- `benchmarks/` — medición de rendimiento y recursos.
- `datasets/` — esquemas, manifiestos y referencias a datos.
- `results/` — resultados, informes y evidencias.
- `scripts/` — operaciones reproducibles.
- `tests/` — pruebas unitarias, integración y regresión.
- `docs/` — arquitectura, contratos, decisiones y manuales.

Esta es la estructura objetivo. Los directorios y servicios se consideran implementados únicamente cuando existan en el repositorio y estén respaldados por pruebas.

## 8. Estado del producto

El repositorio ya contiene una base de evaluación, inventarios, configuración de runtimes, benchmarks, certificación y resultados experimentales. La consolidación del producto integral continúa.

La presencia de un archivo, módulo, menú o pantalla no demuestra por sí sola que una capacidad esté terminada. Cada módulo debe tener contratos definidos, implementación propia, pruebas, integración y evidencia de funcionamiento.

## 9. Regla de gobierno

Todo desarrollo nuevo que pertenezca a IA-LAB debe realizarse en este repositorio. Las contribuciones deben entrar mediante ramas y Pull Requests acotados, con revisión de cambios, pruebas y evidencia. No se deben incorporar cambios ajenos ni arrastrar historias de commits de otros proyectos como sustituto de una migración controlada.

**Objetivo final:** un IA-LAB autónomo, integral, ejecutable y verificable, capaz de investigar, desarrollar, entrenar, calibrar, optimizar, evaluar y entregar capacidades de inteligencia artificial bajo su propio gobierno.
