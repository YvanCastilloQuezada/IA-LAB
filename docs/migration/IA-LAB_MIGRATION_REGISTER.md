# IA-LAB — Registro de migración e integración

**Repositorio destino canónico:** `YvanCastilloQuezada/IA-LAB`  
**Rama de trabajo:** `feat/ia-lab-cockpit-navigation`  
**Corte de auditoría:** 2026-12-09  
**Estado global:** `PARTIAL` — inventario inicial basado en árboles GitHub; no equivale a migración integral.

## 1. Regla de alcance

Todo código y activo que pertenezca funcionalmente a IA-LAB debe converger en este repositorio, incluida su aplicación, frontend, backend, APIs, servicios, runtimes, entrenamiento, evaluación, memoria, experimentación, benchmarks y operación.

La clasificación se hace por propiedad funcional, no por el nombre del repositorio de origen. No se incorporan a ciegas sistemas completos ni dependencias exclusivas de ARKI/IA-ARE. Cada componente debe tener procedencia, licencia cuando aplique, hashes, dependencias, destino, pruebas y estado.

## 2. Fuentes identificadas y evidencia consultada

| Fuente | Referencia comprobada | Evidencia observable | Disposición inicial |
|---|---|---|---|
| `YvanCastilloQuezada/IA-LAB` | base `7456787a07c90c15fae87639ff6e28a6e27100ed` | 75 entradas en el árbol de `main`; contiene evaluation, datasets, runtime, inventory, results, tests y scripts | Base canónica; conservar y auditar contenido existente |
| `YvanCastilloQuezada/IA-LAB` | rama `integration/are-c51`, commit `bb80a518cc2dedb533ae5e3ee33e214f5fb5e140` | Árbol de 26 entradas; 15 archivos, en su mayoría documentación/README; no demuestra integración completa del harness C5.1 | No tratar como migración integral; comparar y rescatar solo cambios únicos tras diff |
| `YvanCastilloQuezada/ARE-AI-MODEL-LAB` | `main` / `feat/are-eval-02-c51-multistage-harness`, commit `8b1dd7454ffbc3ba9a71969995581081d6ddcf0b` | Árbol publicado de 2 archivos | No hay base GitHub suficiente para migrar el laboratorio local completo |
| `YvanCastilloQuezada/ARE-AI-MODEL-LAB` | `feat/research-harness-v2.2`, commit `5e00ccc588a376e74fb215ee10608802ddcfc21e` | Árbol publicado de 5 archivos; incluye un research harness de 1,065 líneas y test de 296 líneas | Comparado contra la versión ya presente en IA-LAB; la versión destino es sustancialmente más extensa y no debe sobrescribirse |
| `YvanCastilloQuezada/sicl-web` | commit `a7707cd502e1c99d4f24e3938d7708cbda8fec7d` | Árbol de 2,710 entradas; el commit contiene el cockpit como archivo, pero no los módulos de soporte importados por él | Fuente de interfaz parcial; integración bloqueada por dependencias ausentes |
| `/home/arki/ARE-AI-MODEL-LAB-C5.1-GIT` | ruta local citada en trabajo previo; no accesible desde GitHub | El contenido actual, ramas locales, working tree y hashes no se pueden verificar desde esta sesión | Requiere inventario ejecutado en el servidor del usuario |
| `/home/arki/AI-LAB` | ruta local citada en trabajo previo; no accesible desde GitHub | El contenido actual y su relación con la base canónica no se pueden verificar desde esta sesión | Requiere inventario ejecutado en el servidor del usuario |

## 3. Inventario inicial del repositorio canónico

El árbol de `main` ya contiene, entre otros:

- `evaluation/are_batch_budget.py`
- `evaluation/are_eval02_runner.py`
- `evaluation/are_experiment_store.py`
- `evaluation/are_research_harness.py`
- `evaluation/certification.py`
- `evaluation/memory/rag_memory.py`
- `datasets/ARE-EVALUACION-02-115-PREGUNTAS.json`
- `datasets/ARE-EVALUACION-02-PROTOCOLO.md`
- `inventory/models.json`
- `runtime/start_llama_3060.sh`
- `runtime/start_llama_a400.sh`
- `scripts/benchmark.py`
- `scripts/build_inventory.py`
- `scripts/run_full_evaluation.sh`
- pruebas para runner y harness.

Estos activos ya están en el repositorio canónico; no deben duplicarse bajo otra carpeta ni sobrescribirse con copias de origen sin comparación de contenido y linaje.

## 4. Comparación del Research Harness publicado

Se compararon los archivos de `ARE-AI-MODEL-LAB@5e00ccc588a376e74fb215ee10608802ddcfc21e` con los archivos ya existentes en la rama destino de IA-LAB:

| Archivo | Fuente ARE-AI-MODEL-LAB | Destino IA-LAB | Resultado |
|---|---|---|---|
| Research Harness | 38,874 caracteres / 1,065 líneas; blob `8f63ae987f33839383f6533f803413a42ac6521b` | 75,349 caracteres / 2,014 líneas; blob `0a7e1cc96541c3c9ab36d90c87cea91a98dfe4d1` | El destino contiene una implementación más extensa, con soporte adicional de Git, persistencia de experimentos, endurecimiento de filesystem y configuración C5.1. No reemplazar por la versión menor |
| Test Harness V2 | 11,864 caracteres / 296 líneas; blob `6d3185b6b6de91ad57bea2fa01e7c45d2573c229` | 57,227 caracteres / 1,440 líneas; blob `dd62215afd786e60bd60c813fc552f0144ed254c` | El destino contiene una suite mucho más extensa. No duplicar ni reemplazar sin un diff semántico y ejecución de regresión |

**Conclusión:** el contenido publicado de `ARE-AI-MODEL-LAB` no es una fuente más completa que el código ya alojado en IA-LAB para estos dos archivos. Se conserva el destino actual. La procedencia histórica y la equivalencia semántica requieren revisar historial y diffs; longitud mayor no prueba corrección.

## 5. Hallazgos de integración del cockpit

Archivo destino: `client/src/pages/ArkiAiLabCockpitPage.tsx`  
Origen declarado: commit `a7707cd502e1c99d4f24e3938d7708cbda8fec7d` de `sicl-web`.

### Dependencias no resueltas

El archivo importa:

- `./ai-lab/AiLabCopilotPanel`
- `./ai-lab/calibration/useCalibrationState`
- `./ai-lab/calibration/CalibrationPrimitives`

En el árbol del commit de origen consultado no aparecen esos archivos. Tampoco están presentes en el árbol actual de la rama destino. No se pueden declarar resueltos.

### Acoplamientos heredados visibles

El componente todavía contiene:

- Identidad visual y textual `ARKI` / `ARKI v2.0`.
- Texto `Core: SICL`.
- Evento de instalación `arki:pwa-install`.
- Indicador `GPU A · Estado no verificado`.

Esos elementos requieren decisión y adaptación para que el producto sea autónomo. No se deben mantener como dependencias implícitas.

### Navegación incompleta

Los botones de los ocho módulos actualizan `activeModule` y el tooltip. En el código transferido no se observa un renderizado condicional de vistas distintas por módulo. Por tanto, la navegación visible no acredita que los ocho módulos estén implementados.

### Estado

`PARTIAL / NOT INTEGRATED`. La página está transferida como archivo fuente, no como aplicación operativa integrada.

## 6. Matriz de disposición

| Componente | Estado | Acción requerida |
|---|---|---|
| Base de evaluación ya alojada en IA-LAB | EXISTENTE / PENDIENTE DE AUDITORÍA | Comparar con fuentes locales, verificar pruebas y dependencias; evitar duplicados |
| Baterías y protocolo ARE-EVAL-02 | EXISTENTE | Preservar originales, hashes y linaje; distinguir protocolo ARE específico del motor general |
| Resultados ARE-EVAL-03 | EXISTENTE | Mantener evidencia original; verificar integridad y metadatos antes de consolidar |
| Runtime y scripts GPU | EXISTENTE | Auditar secretos, rutas absolutas, supuestos de hardware y reproducibilidad |
| Cockpit React | TRANSFERIDO / NO INTEGRADO | Resolver imports, rutas, package manifest, servicios y pruebas |
| Training & Fine-Tuning UI | MIGRADO COMO PÁGINA Y TEST | `client/src/pages/TrainingFineTuningPage.tsx` y `.test.tsx`; adaptación de `sicl-web@a7707cd`; falta package manifest, ruta, integración de servicios y ejecutar tests en IA-LAB |
| Copiloto IA-LAB | NO LOCALIZADO EN ÁRBOL CONSULTADO | Recuperar fuente exacta y dependencias desde la rama/commit correcto |
| Calibración UI/estado | NO LOCALIZADO EN ÁRBOL CONSULTADO | Recuperar hook, primitivas, tipos, tests y contratos |
| Backend/API propios de IA-LAB | NO VERIFICADO | Inventariar fuentes; definir contratos y persistencia autónomos |
| Training & Fine-Tuning | NO VERIFICADO | Buscar pipelines, datasets, scripts, manifiestos y evidencia local |
| Memory Lab como producto | PARCIAL / AMBIGUO | Separar implementación de memoria de pruebas de memoria bajo evaluation |
| Experiment Management UI/servicios | NO VERIFICADO | Inventariar implementación y enlazar con experiment store existente |
| Benchmark & Evidence | BASE EXISTENTE / INTEGRACIÓN NO VERIFICADA | Auditar reportes, métricas, certificación y UI |
| IA-ARE Integration | INTERFAZ CONCEPTUAL | Definir contrato de publicación/consumo; no introducir dependencia inversa |

## 7. Primer lote de migración aplicado

Se incorporó a la rama destino la página autónoma de configuración de fine-tuning y su suite de pruebas:

- Fuente: `sicl-web@a7707cd502e1c99d4f24e3938d7708cbda8fec7d`.
- Página fuente: `client/src/pages/ArkiAiLabPage.tsx` (blob `76c71a8198fbbe49d2f3f552e956491a13ff29ae`).
- Test fuente: `client/src/pages/ArkiAiLabPage.test.tsx` (blob `5355d0e1d51ef128012683a4ad4f16b4333b2fe1`).
- Destino: `client/src/pages/TrainingFineTuningPage.tsx` y `client/src/pages/TrainingFineTuningPage.test.tsx`.
- Se adaptó la identidad textual ARKI a IA-LAB y se conservó la advertencia de que el componente es una preconfiguración local: no ejecuta entrenamiento ni envía jobs.

**Estado del lote:** archivos transferidos y adaptados; integración de aplicación y ejecución de pruebas todavía no verificadas. El repositorio destino no tiene aún un `package.json` ni configuración de cliente en el árbol consultado. No declarar el test como PASS hasta instalar/configurar el frontend y ejecutarlo dentro de IA-LAB.

## 8. Bloqueos que impiden declarar migración completa

1. No se dispone del árbol ni del working tree local de `/home/arki/ARE-AI-MODEL-LAB-C5.1-GIT`.
2. No se dispone del árbol local de `/home/arki/AI-LAB`.
3. Los imports del cockpit no están disponibles en el árbol de origen consultado.
4. No se ha comprobado un backend IA-LAB independiente ni su contrato con el frontend.
5. No se ha ejecutado instalación, build, typecheck, pruebas ni E2E dentro de este repositorio destino.

## 9. Siguiente secuencia de trabajo

1. Obtener inventarios locales reproducibles de las dos rutas no accesibles.
2. Comparar cada archivo con los activos existentes en IA-LAB por hash y contenido.
3. Clasificar: incorporar, adaptar, ya existente, duplicado, externo, ARKI/IA-ARE específico, generado, excluido con motivo o pendiente.
4. Recuperar los componentes exactos de cockpit/copiloto/calibración y sus tests.
5. Definir e implementar aplicación independiente `client/` + `server/` y contratos API, evitando imports de SICL/ARKI.
6. Migrar por lotes pequeños con manifiesto de procedencia y regresión por lote.
7. Ejecutar regresión integral y validar despliegue antes de declarar cada módulo operativo.



## 11. Rutas completas recuperadas del historial aportado por el usuario

Estas rutas aparecen literalmente en el archivo de continuidad entregado para esta auditoría. Se registran como rutas de trabajo declaradas, no como prueba de que hoy existan o estén sincronizadas en el servidor.

| Rol | Ruta | Activos señalados | Tratamiento |
|---|---|---|---|
| Clon temporal/destino de trabajo | `/home/arki/IA-LAB-WORK` | clon de GitHub IA-LAB; staging, commits y pruebas locales | Ruta histórica de trabajo; confirmar estado actual antes de reutilizar |
| Fuente principal de harness C5.1 | `/home/arki/ARE-AI-MODEL-LAB-C5.1-GIT` | `engine/are_eval02_runner.py`, `engine/are_research_harness.py`, `engine/are_batch_budget.py`, `engine/are_experiment_store.py` | Fuente principal a comparar contra evaluación ya alojada |
| Baterías C5.1 | `/home/arki/ARE-AI-MODEL-LAB-C5.1-GIT/battery/` | `ARE-EVALUACION-02-115-PREGUNTAS.json`, `ARE-EVALUACION-02-PROTOCOLO.md` | Ya existe una batería y protocolo con esos nombres en IA-LAB; comparar SHA-256, no copiar a ciegas |
| Tests C5.1 | `/home/arki/ARE-AI-MODEL-LAB-C5.1-GIT/tests/` | `test_are_harness_v2.py`, `test_are_harness_budget_contract.py`, `test_are_eval02_runner.py` | Los tres nombres ya existen en IA-LAB; verificar hash y regresión |
| Resultados C5.1 | `/home/arki/ARE-AI-MODEL-LAB-C5.1-GIT/results/ARE-EVAL-03/` | checkpoints, manifiestos, reportes y sesiones de evaluación | En GitHub hay manifiestos/checkpoints/reportes seleccionados; no hay evidencia de que estén todos los datos crudos |
| Configuración C5.1 | `/home/arki/ARE-AI-MODEL-LAB-C5.1-GIT/config/are-eval02-c51.env` | configuración de evaluación | En IA-LAB existe `runtime/are-eval02-c51.env`; comparar, pero no versionar rutas locales ni identificadores de hardware sin necesidad |
| Modelos GGUF | `/home/arki/ARE-AI-MODEL-LAB-C5.1-GIT/models/` | seis modelos y archivos draft/MTP referenciados por inventario | No copiar pesos a Git; mantener fuera del repositorio y validar SHA-256 en la máquina |
| Memoria ARE de origen | `/home/arki/ARE-RECOVERY-WORKSPACE/GitHubRestore/are/reconciliation/memory.py` | implementación RAG endurecida propuesta como origen | La memoria alojada en IA-LAB importa dependencias de ARE; requiere desacoplamiento real |
| Snapshot ARE consultado por configuración | `/home/arki/ARE-AI-MODEL-LAB/datasets/ARE-RECOVERY-ENGINE-HEAD-d6051219996915ec49d426615058708777d7b2ce` | snapshot read-only indicado por `ARE_SOURCE` | Mantener como referencia externa de experimento, no como dependencia de ejecución de IA-LAB |
| Runtime llama.cpp | `/home/arki/ARE-AI-MODEL-LAB/runtime/llama.cpp-b12971/llama-b12971/llama-server` | binario llama-server usado por scripts | Dependencia externa explícita; IA-LAB debe detectar/versionar el runtime y permitir configuración, no asumir esta ruta fija |

### Conclusión sobre las rutas

El material sí identifica los orígenes principales para evaluación, baterías, tests, resultados, configuración, modelos, memoria y runtime. No es necesario volver a pedir esas rutas. Lo que falta no es que el usuario las repita: es verificar el contenido local actual y comparar hashes contra los archivos ya alojados. La única verificación que no puede obtenerse de GitHub es el estado real del disco del servidor.

## 12. Auditoría del estado real de `main` en GitHub

Se consultó directamente el árbol recursivo actual de `main` en el repositorio canónico:

- Commit: `7456787a07c90c15fae87639ff6e28a6e27100ed`.
- 75 entradas, 49 archivos rastreados.
- El repositorio **no es solo README y .gitkeep**: ya contiene harness, runner, budget, experiment store, batería de 115 preguntas, protocolo, memoria RAG, inventario de seis modelos, scripts de benchmark/orquestación, dos lanzadores llama.cpp, tres archivos de tests y resultados ARE-EVAL-03 seleccionados.
- La afirmación antigua de que todo el código funcional debía copiarse desde cero es obsoleta y queda descartada.

### Componentes ya presentes

| Área | Evidencia en `main` | Evaluación |
|---|---|---|
| Evaluation Engine | cuatro módulos Python en `evaluation/` | Existe; falta regresión reproducible en el repositorio destino |
| Dataset | batería 115 preguntas y protocolo | Existe; falta verificar SHA-256 contra fuente local |
| Tests | tres suites de runner/harness/budget | Existen; no se ha demostrado que los 61 tests mencionados correspondan al estado actual |
| Memory | `evaluation/memory/rag_memory.py` y README | Existe código, pero no es autónomo ni queda acreditada su robustez anunciada |
| Model inventory | seis modelos con hashes y rutas absolutas | Existe; las rutas apuntan al laboratorio externo |
| Runtime | dos scripts y configuración C5.1 | Existe, pero depende de rutas absolutas fuera de IA-LAB |
| Benchmark | `scripts/benchmark.py` | Existe; medición preliminar, no benchmark formal completo |
| Orchestration | `scripts/run_full_evaluation.sh` | Existe; ejecuta el harness desde el repositorio externo C5.1 |
| Results | checkpoints, manifiestos y cuatro reportes de preguntas distribuidos en tres batches | Evidencia parcial; no representa cobertura completa de 115 preguntas |
| Frontend/backend | no hay `package.json`, `client/` funcional ni `server/` en `main` | No implementado en la rama principal |

## 13. Hallazgos técnicos que afectan la funcionalidad

### 13.1 Orquestador no autónomo

`scripts/run_full_evaluation.sh` define:

- `LAB=/home/arki/IA-LAB-WORK`
- `MODEL_DIR=/home/arki/ARE-AI-MODEL-LAB-C5.1-GIT`

Luego ejecuta `engine/are_research_harness.py` desde `MODEL_DIR`, no desde IA-LAB. También escribe el checkpoint de evaluación en el repositorio externo y solo usa IA-LAB para benchmark y certificación. Por tanto, el orquestador no demuestra que IA-LAB pueda ejecutar su evaluación de forma independiente.

Además, los errores de benchmark, arranque de servidores, harness y certificación se convierten en advertencias mediante `|| echo WARN`; el script puede terminar con mensaje `ORQUESTACION COMPLETADA` aunque fallen pasos críticos. Esto viola el criterio de no declarar PASS sin evidencia.

### 13.2 Runtime acoplado a rutas externas

Los dos scripts de arranque dependen de:

- modelos bajo `/home/arki/ARE-AI-MODEL-LAB-C5.1-GIT/models/`;
- binario bajo `/home/arki/ARE-AI-MODEL-LAB/runtime/llama.cpp-b12971/llama-b12971/llama-server`.

No existe configuración portable por variables de entorno ni resolución relativa al laboratorio. La aplicación IA-LAB no controla aún el ciclo de vida de su runtime.

### 13.3 Configuración versionada con datos de máquina

`runtime/are-eval02-c51.env` contiene rutas absolutas, UUID de GPU y políticas de la máquina. No contiene una credencial visible en el contenido inspeccionado, pero sí configuración específica del host. Debe separarse en plantilla versionada y configuración local ignorada por Git.

### 13.4 Memoria RAG no desacoplada ni acreditada

`evaluation/memory/rag_memory.py`:
- importa `are.intelligence.code.python`, dependencia del paquete ARE externo;
- ejecuta `sys.exit(1)` al importar el módulo si falta VecRecall, lo cual puede terminar procesos consumidores;
- el ejemplo documentado pasa `authorized_roots` como strings, pero la implementación invoca `root.resolve()`, que requiere objetos Path;
- el método de deriva obtiene el score de la búsqueda RAG y lo usa como similitud con el ancla; no compara la consulta contra un embedding del objetivo anclado. El umbral 0.45 no prueba deriva respecto del objetivo;
- la inicialización de memoria SQLite se realiza en varios métodos y no se observa una transacción común para todas las operaciones.

La memoria existe como código importado, pero las afirmaciones de cinco capas de endurecimiento y detección de deriva correcta no están demostradas. Se debe portar/desacoplar el analizador ARE, corregir tipos y algoritmo, y crear pruebas propias antes de llamarla Memory Lab funcional.

### 13.5 Certificador emite estado positivo sin verificar la cadena

`evaluation/certification.py`:
- no calcula el SHA-256 del archivo GGUF real; toma el hash declarado en `inventory/models.json`;
- si la batería o los resultados no existen, asigna `None` y aun así emite `CERTIFIED_FOR_EVALUATION`;
- no valida que los resultados correspondan al modelo, batería, protocolo o ejecución declarados;
- el campo `certificate_sha256` es un hash autocontenido, no una firma digital ni una certificación criptográfica de identidad.

Por tanto, el estado positivo actual puede emitirse sin prueba de que el modelo ni la evaluación estén presentes. No debe utilizarse para certificar hasta cerrar esos defectos.

### 13.6 Benchmark preliminar

`scripts/benchmark.py` mide una llamada por endpoint y consulta VRAM global con `nvidia-smi`. No controla warm-up, repeticiones, concurrencia, temperatura, estado inicial, dispersión ni identidad del artefacto servido. El campo de tokens depende de que el endpoint devuelva `usage.completion_tokens`. Es un smoke benchmark, no una comparación experimental certificable.

## 14. Estado consolidado corregido

| Área | Estado verificable |
|---|---|
| Código base de evaluación en GitHub | PRESENTE |
| Batería/protocolo de 115 preguntas | PRESENTE; hash contra fuente local pendiente |
| Tests de evaluación | PRESENTES; ejecución en IA-LAB no verificada |
| Resultados ARE-EVAL-03 | PARCIALES; no prueban ejecución completa de 115 preguntas |
| Inventario de seis modelos | PRESENTE; hashes no revalidados en host |
| Lanzadores llama.cpp | PRESENTES; acoplados a rutas externas |
| Orquestación | PRESENTE; no autónoma y puede ocultar fallos |
| Memoria RAG | PRESENTE; dependencia ARE y defectos técnicos pendientes |
| Certificación | PRESENTE; lógica de aceptación defectuosa |
| Benchmark | PRESENTE; nivel smoke, no benchmark reproducible formal |
| Frontend de aplicación | NO ESTÁ EN `main`; solo transferencias parciales en PR |
| Backend/API de IA-LAB | NO VERIFICADO / NO PRESENTE EN ÁRBOL |
| Training/Fine-Tuning ejecutable | NO DEMOSTRADO; la UI migrada es solo configuración |
| Independencia operativa de IA-LAB | NO CUMPLIDA |

**Conclusión de auditoría:** IA-LAB no parte de cero: ya tiene un núcleo de evaluación y activos experimentales. Pero no está terminado ni es autónomo. Los defectos principales son de integración, acoplamiento por rutas externas, memoria no independiente, certificador que puede emitir falsos positivos, benchmark preliminar y ausencia de aplicación frontend/backend en `main`.


## 15. Criterio de cierre

La migración total solo se declara cuando todos los componentes identificados tienen una disposición explícita, todos los componentes IA-LAB aceptados están incorporados y conectados, no quedan dependencias accidentales hacia ARKI/SICL, y las pruebas y evidencias del producto integrado son satisfactorias.

**Estado actual: núcleo experimental existente; autonomía e integración de producto NO DEMOSTRADAS.**
