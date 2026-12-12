# IA-LAB — Procedimiento operativo LO-01 / LO-02 / LO-03

**Tipo de documento:** Runbook de arquitectura, operación, pruebas y controles de activación
**Alcance:** Observación local, captura de observaciones de conectores y persistencia/publicación controlada
**Rama de implementación:** `integration/local-observer-publisher`
**Implementación LO-02:** `98a30b4056a8d0f5ff16e49d2eb00a7c133194da`
**Documentación inicial:** `d1c440baba04cc145e826d5060ccba80acc178e8`
**PR de integración:** [PR #9 — LO-02](https://github.com/YvanCastilloQuezada/IA-LAB/pull/9), abierto como Draft
**Principio operativo:** CERO DEUDA. No publicar ni activar componentes sin evidencia.

---

## 1. Propósito y contexto del sistema

Este procedimiento explica cómo operan conjuntamente LO-01, LO-02 y LO-03.
No son tres nombres intercambiables: cubren etapas distintas de un mismo
flujo de observabilidad y persistencia.

LO-01 inspecciona de forma explícita un repositorio/worktree local y produce
observaciones sobre su estado. LO-03 define el contrato de observaciones
normalizadas procedentes de agentes/conectores y su adaptación al flujo de
persistencia. LO-02 proporciona la frontera durable local y el único camino
de publicación hacia el Activity Ledger central.

LO-02 introduce un mecanismo durable para trasladar observaciones locales
del sistema IA-LAB hacia el Activity Ledger central.

Su objetivo es desacoplar la observación de los repositorios y procesos
locales de la persistencia central.

La observación local no debe depender de que el servicio central esté
disponible en ese instante.

Los eventos se guardan primero en una Outbox SQLite local. Un Publisher
independiente reclama esos eventos y los transmite al Ledger central.

Esto permite:

- Conservar eventos cuando el servicio central no está disponible.
- Reintentar publicaciones fallidas.
- Evitar duplicados mediante claves de idempotencia.
- Detectar conflictos cuando se reutiliza una identidad con contenido distinto.
- Recuperarse de una respuesta perdida después de que el servidor central
  ya haya confirmado la transacción.
- Mantener separado el almacenamiento local de eventos y la memoria central.

## 2. Arquitectura

Flujo lógico:

    Observadores / agentes locales
              |
              v
       SQLite Sink / Observer
              |
              v
       Local SQLite Outbox
              |
              v
       Local Event Publisher
              |
              v
       HTTP API central
              |
              v
       Project Activity Ledger

Responsabilidades:

### LO-01 — Local Observer

Inspecciona un repositorio/worktree Git configurado y construye un resultado
de observación local. La inspección se ejecuta de forma explícita; el estado
del servicio declara `automatic_scanning: false` y
`automatic_collection: false`. No debe interpretarse como un daemon que
vigila continuamente los repositorios.

Su razón de existir es obtener evidencia estructurada del estado local sin
que cada consumidor implemente su propia inspección Git ni escriba por su
cuenta en el Ledger central. El escaneo y su persistencia son operaciones
distintas: `scan_local_repository()` inspecciona; `persist_local_repository_scan()`
inspecciona y encola el resultado en la Outbox compartida.

El Observer aplica exclusiones por nombres/rutas sensibles (por ejemplo,
archivos de entorno, claves y credenciales). Esta protección reduce la
captura accidental de archivos sensibles, pero no constituye una garantía
universal de que cualquier secreto embebido en cualquier contenido quede
detectado. La política de evidencia/redacción de LO-03 es una defensa
adicional, no una autorización para introducir secretos.

### LO-03 — Contrato de observaciones de agentes y conectores

LO-03 resuelve la interoperabilidad: los conectores no deben enviar objetos
arbitrarios directamente al Ledger. Recogen observaciones mediante el
contrato del conector, las normalizan a `NormalizedAgentEvent` y pasan por
`AgentEventLedgerBridge`.

El Bridge valida el tipo y versión del evento, exige identidad del productor,
instancia y evento, sanea la evidencia en la frontera de persistencia,
impone un límite de tamaño y deriva una clave idempotente estable a partir
de `producer_id`, `source_instance_id` y `event_id`. No realiza HTTP, no abre
bases de datos y no ejecuta tareas en segundo plano: delega la persistencia
a un `EventSink`.

El `SQLiteActivityEventSink` adapta el evento normalizado al contrato de
Activity Event V2 y lo encola en LO-02. Conserva metadatos LO-03 bajo claves
`lo03_*` del payload. Un recibo `queued` o `duplicate` permite reconocer la
observación del conector; `conflict`, recibos inválidos y errores no deben
reconocerse como persistencia correcta.

LO-03 existe para que la captura de agentes sea validable, normalizada,
trazable e idempotente antes de abandonar el entorno local. El ACK al
conector confirma persistencia local en Outbox, no registro central.

### Local SQLite Outbox

Es el almacenamiento durable intermedio.

Mantiene los eventos pendientes y su estado de publicación. Gestiona
identidad idempotente, huellas de contenido, reclamaciones, leases,
reintentos y conflictos.

### Local Event Publisher

Es el único componente de esta arquitectura responsable de enviar eventos
de la Outbox al servicio central.

Reclama eventos pendientes, realiza las solicitudes HTTP y actualiza
el estado local según la respuesta.

### Project Activity Ledger

Es el destino central. Decide si el evento es nuevo, duplicado o conflictivo.

Endpoint de publicación:

    POST /api/project-memory/activity-events

El parámetro `ledger_url` del Publisher representa la URL base del servicio,
no la ruta completa del endpoint.

## 3. Contrato e idempotencia

Los eventos usan el contrato V2.

Entre sus campos de identidad están:

- `producer_id`
- `idempotency_key`

La identidad de publicación no debe confundirse con el identificador
asignado por el Ledger central (`ledger_event_id`).

El servidor central responde a una publicación nueva con un identificador
de evento. Una repetición con la misma identidad y contenido devuelve
el mismo identificador. Una reutilización de identidad con contenido
diferente genera un conflicto.

Comportamiento esperado:

| Situación | Respuesta central | Resultado local |
|---|---|---|
| Evento nuevo | HTTP 200, `recorded=true` | `delivered` |
| Mismo evento repetido | HTTP 200, mismo `event_id` | `delivered` |
| Misma identidad, contenido distinto | HTTP 409 | `conflict` |
| Error temporal o timeout | Error recuperable | `pending` para reintento |
| Rechazo de autenticación/autorización (401, 403) | Error no recuperable hasta corregir credenciales/política | `failed` |
| Error permanente (404, 413, 422 y otros estados inesperados) | Error no recuperable | `failed` |

El Publisher solo considera exitoso un HTTP 200 si el cuerpo contiene
un `recorded=true` válido y un `event_id` no vacío.

La Outbox no debe marcar un evento como entregado por el mero hecho
de recibir un HTTP 200 sin validar el contrato de respuesta.

## 4. Estados de la Outbox

Los estados operativos principales son:

- `pending`: evento pendiente o programado para reintento.
- `delivered`: publicación confirmada por el Ledger central.
- `failed`: error permanente de publicación.
- `conflict`: identidad reutilizada con contenido incompatible.

La Outbox utiliza transacciones SQLite y reclamaciones con leases.
La reclamación evita que varios procesos publiquen simultáneamente
el mismo evento sin coordinación.

Los leases y sus mecanismos de fencing protegen la propiedad temporal
de los eventos reclamados.

## 5. Persistencia y separación de bases de datos

Se deben mantener separadas:

- `IA_LAB_OUTBOX_DB`: base SQLite de eventos locales pendientes.
- `IA_LAB_MEMORY_DB`: base de datos configurada para la memoria de IA-LAB.
  La relación física entre esa base y el servicio Activity Ledger depende
  del despliegue y no se debe asumir sin verificar su configuración.

No se debe configurar ambas variables para apuntar al mismo archivo.

La Outbox debe tener persistencia independiente. No se debe usar
la base de memoria central como sustituto del almacenamiento local.

Las rutas relativas deben resolverse según las reglas implementadas
por el módulo de Outbox; se recomienda utilizar rutas absolutas
en despliegues y servicios.

## 6. Seguridad y activación

El Publisher está desactivado por defecto en el flujo normal de la aplicación.

La aplicación no debe iniciar automáticamente un proceso Publisher
de producción.

El proceso de publicación se ejecuta mediante el CLI independiente.

La variable `IA_LAB_PUBLISH` se utiliza en el contexto del CLI y debe
mantenerse desactivada hasta completar la configuración y autorización
del despliegue.

**No activar el Publisher en producción hasta verificar:**

1. La instalación del mismo secreto Bearer en Publisher y Ledger mediante un gestor de secretos aprobado.
2. La URL base HTTPS del Ledger y la validación de certificados.
3. Los permisos de red y acceso.
4. La política de reintentos, alertas y supervisión.
5. La separación efectiva entre las bases SQLite.
6. El procedimiento de parada, rotación coordinada y recuperación.

El contrato de autenticación está implementado y probado en CI; esas pruebas
no demuestran que el secreto o TLS estén configurados correctamente en un
entorno desplegado.

No introducir credenciales en el repositorio, README, argumentos visibles
del proceso ni registros de ejecución.

## 7. Cómo inspeccionar e iniciar el Publisher

Trabajar desde la raíz del repositorio:

    cd /home/arki/AI-LAB-PR8-INTEGRATION

Utilizar el entorno virtual validado:

    VENV="/home/arki/.venvs/ia-lab-pr8"

Verificar Python:

    "$VENV/bin/python" --version

Consultar las opciones reales del CLI:

    cd server
    PYTHONPATH="$PWD" "$VENV/bin/python" -m app.publish_local_outbox --help

El CLI implementa los modos:

- `--once`: ejecuta un ciclo de publicación y termina.
- `--loop`: ejecuta el ciclo de publicación de manera continua.

Antes de iniciar, confirmar en la ayuda y en la configuración del entorno
los argumentos y variables requeridos por la versión instalada.

### Variables de configuración del CLI

| Variable | Valor predeterminado | Regla |
|---|---:|---|
| `IA_LAB_PUBLISH` | `false` | Acepta `1`, `true`, `yes` u `on` para habilitar |
| `IA_LAB_LEDGER_URL` | Sin valor | Obligatoria cuando se habilita; HTTPS remoto obligatorio, HTTP solo loopback |
| `IA_LAB_ACTIVITY_INGEST_TOKEN` | Sin valor | Obligatoria; mínimo 32 caracteres; secreto Bearer compartido con el Ledger |
| `IA_LAB_OUTBOX_DB` | Ruta interna de Outbox | Ruta SQLite; si no se define, se usa la ruta predeterminada del módulo |
| `IA_LAB_PUBLISH_BATCH_SIZE` | `25` | Entero positivo; el Publisher admite máximo 1000 |
| `IA_LAB_PUBLISH_TIMEOUT_SECONDS` | `20` | Número positivo y finito |
| `IA_LAB_PUBLISH_LEASE_SECONDS` | `60` | Entero positivo; máximo 3600 y mayor que el timeout |
| `IA_LAB_PUBLISH_INTERVAL_SECONDS` | `5` | Número positivo y finito |

El Publisher construye el endpoint añadiendo
`/api/project-memory/activity-events` a la URL base configurada.
La URL debe utilizar HTTPS para destinos remotos. HTTP solo se permite para `localhost`, `127.0.0.1` o `::1` en pruebas/desarrollo local. Se rechazan credenciales embebidas, query y fragmento en la URL.

El lease debe ser estrictamente mayor que el timeout HTTP.
El tamaño del lote y el lease tienen límites superiores validados
por el constructor del Publisher.

`IA_LAB_OUTBOX_DB` debe apuntar a una base local independiente
de `IA_LAB_MEMORY_DB`. Si se omite, SQLiteEventOutbox utiliza
su ruta predeterminada en
`server/data/local_event_outbox.sqlite3`.

Estas variables describen la configuración implementada. El CLI valida la presencia y longitud mínima del secreto antes de construir el Publisher. El endpoint central también exige el mismo secreto mediante `Authorization: Bearer`.

### Ejecución de una sola pasada

Usar `--once` únicamente después de configurar el entorno y verificar
la autenticación del servicio central.

    PYTHONPATH="$PWD" "$VENV/bin/python" -m app.publish_local_outbox --once

### Ejecución continua

Usar `--loop` únicamente en un entorno autorizado, con supervisión
del proceso y procedimiento de parada.

    PYTHONPATH="$PWD" "$VENV/bin/python" -m app.publish_local_outbox --loop

Los comandos anteriores describen los modos del CLI. No constituyen
autorización para activar producción.

El Publisher permanece desactivado por defecto:
`IA_LAB_PUBLISH=false`. En ese estado, tanto `--once` como `--loop`
imprimen `PUBLISH_DISABLED` y terminan con código 2.

Para habilitar la ejecución, el CLI exige `IA_LAB_PUBLISH=true`,
`IA_LAB_LEDGER_URL` y `IA_LAB_ACTIVITY_INGEST_TOKEN` con al menos
32 caracteres. El Publisher rechaza HTTP para destinos remotos; HTTP solo
se permite en loopback para pruebas/desarrollo. También admite los
parámetros de lote, timeout, lease e intervalo documentados en esta sección.

IMPORTANTE: el contrato Bearer está implementado en el endpoint y en el Publisher. La instalación segura del secreto, la configuración de TLS/certificados y la validación en un entorno desplegado siguen pendientes. No habilitar publicación contra producción.

Para detener el modo continuo, utilizar el mecanismo de parada del proceso
supervisado. El CLI contempla señales SIGINT y SIGTERM.

## 8. Validación realizada

### T70.58 — Regresión del servidor

Entorno: Python 3.12.15 en la ejecución registrada.

Resultado:

- Suite completa: 162 passed.
- Fallos: 0.
- Advertencia: compatibilidad futura de Starlette TestClient con HTTPX.
- Compilación Python: PASS.
- Diff check: PASS.

### T70.60 — Prueba E2E

Entorno: Python 3.14.4.

Se probaron cuatro escenarios con bases SQLite temporales:

1. Publicación nueva:
   - Evento encolado.
   - Publisher lo entregó.
   - Ledger central contiene una fila.

2. Duplicado:
   - Segundo Publisher y segunda Outbox.
   - Se reutilizó la misma identidad.
   - Se obtuvo el mismo `event_id`.
   - El Ledger central conservó una sola fila.

3. Conflicto central:
   - Misma identidad y contenido diferente.
   - El servidor respondió HTTP 409.
   - La Outbox terminó en `conflict`.
   - El evento central original permaneció intacto.

4. Pérdida de ACK:
   - El servidor confirmó el commit central.
   - La respuesta se perdió de forma simulada.
   - El primer intento quedó `pending`.
   - El reintento obtuvo el mismo `event_id`.
   - La Outbox terminó `delivered`.
   - El Ledger central conservó una sola fila.

Resultado:

    T70.60_RESULT=PASS
    TEMPORARY_DATABASES_ONLY=YES
    PRODUCTION_PUBLISHER_ACTIVATED=NO

Los cuatro escenarios pasaron.

### T70.61 — Cierre de integración

Resultado:

- 162 pruebas aprobadas.
- 0 fallos.
- `compileall`: PASS.
- `git diff --cached --check`: PASS.
- 16 archivos staged.
- 2.182 inserciones y 229 eliminaciones.

### T70.62 — Commit

Commit:

    98a30b4056a8d0f5ff16e49d2eb00a7c133194da

Mensaje:

    feat(observer): add durable local outbox publisher

El commit contiene 16 archivos y el árbol de trabajo quedó limpio.

## 9. Archivos principales

Implementación:

- `server/app/local_observer_outbox.py`
- `server/app/local_observer_publisher.py`
- `server/app/publish_local_outbox.py`
- `server/app/local_observer.py`
- `server/app/main.py`
- `server/app/observation_service.py`

Integración de conectores:

- `server/app/agent_connectors/ledger_bridge.py`
- `server/app/agent_connectors/sqlite_sink.py`

Pruebas:

- `server/tests/test_local_observer_publisher.py`
- `server/tests/test_local_observer.py`
- `server/tests/test_observation_service.py`
- `server/tests/test_observations_api.py`
- `server/app/agent_connectors/tests/`

## 10. Estado de integración y publicación

La rama `integration/local-observer-publisher` está publicada en `origin`.
El HEAD publicado y verificado es `d1c440baba04cc145e826d5060ccba80acc178e8`.
La rama contiene los commits de implementación y documentación. El PR #9
está abierto como Draft y apunta a `feat/project-memory-roadmap`, no a `main`.

El PR abierto no equivale a aprobación, merge ni despliegue. Mantener la
integración bajo revisión hasta completar los controles de autenticación,
configuración y CI aplicables.

## 11. Procedimiento de operación de extremo a extremo

### 11.1 Preparación del entorno

1. Trabajar en un worktree dedicado y confirmar rama/HEAD antes de modificar.
2. Instalar las dependencias del servidor conforme al lockfile y al entorno
   virtual del proyecto. No mezclar intérpretes del sistema con el venv.
3. Definir `IA_LAB_OUTBOX_DB` como ruta SQLite local persistente, escribible
   y separada de `IA_LAB_MEMORY_DB`.
4. Hacer que el usuario del proceso tenga permisos mínimos sobre el directorio
   y el archivo SQLite. Proteger también backups y logs.
5. No configurar todavía `IA_LAB_PUBLISH=true`.



### Validación reproducible del HEAD 9787077

Ejecución local confirmada después de sincronizar
`integration/local-observer-publisher` al commit
`9787077a7254671f665990a6a7b45b85ab5f630e`:

- Python: 3.14.4.
- Conectores (`app/agent_connectors/tests`): 50 passed.
- Pruebas LO-01 / LO-02 / LO-03 (`test_local_observer.py`,
  `test_local_observer_publisher.py`, `test_observation_service.py`,
  `test_observations_api.py`): 84 passed.
- Suite completa del backend: 162 passed.
- `compileall`: PASS.
- CLI `--help`: PASS.
- CLI `--once` con `IA_LAB_PUBLISH` no definido: permanece desactivado
  (`PUBLISH_DISABLED`, código 2), como exige el control de seguridad.
- Worktree limpio y HEAD local igual al remoto.

Advertencia no bloqueante: Starlette informa que el uso de `httpx` con
`starlette.testclient.TestClient` está obsoleto y recomienda `httpx2`.
No se modificaron dependencias como parte de esta validación.

Esta evidencia acredita pruebas locales sobre el HEAD indicado; no acredita
ejecución de GitHub Actions ni autenticación/despliegue contra un Ledger real.

### 11.2 Ejecutar la observación LO-01

Configurar `IA_LAB_OBSERVER_ROOT` con la ruta absoluta del repositorio Git
que se desea inspeccionar. El directorio debe existir y ser accesible. Esta
variable es leída por `ObservationService` en
`server/app/observation_service.py`; no es una variable consumida directamente
por `server/app/local_observer.py`.

La operación es explícita desde `ObservationService`:

- `scan_local_repository()` devuelve el resultado del escaneo sin encolarlo.
- `persist_local_repository_scan()` ejecuta el escaneo y persiste el evento
  en la Outbox compartida.

Usar la API/operación administrativa ya expuesta por la versión instalada
para invocar estas acciones. No inventar rutas HTTP: consultar el OpenAPI
local o las rutas registradas en `server/app/main.py` antes de automatizar
una llamada. El estado del servicio informa que el escaneo automático está
apagado; no instalar un cron ni un watcher como sustituto de este contrato.

Criterio de aceptación: el escaneo identifica el repositorio configurado,
produce el resultado esperado y no requiere conexión con el Ledger central.
Para la variante persistente, el recibo debe indicar `queued` o `duplicate`.
`recorded_count` debe seguir en cero en esta etapa: todavía no hay ACK central.

### 11.3 Recibir observaciones LO-03

Cada conector debe implementar `health()`, `collect_pending()` y
`acknowledge(ids)`. `ObservationService.collect_connector()`:

1. Comprueba la salud del conector.
2. Obtiene las observaciones pendientes.
3. Normaliza cada observación con `normalize_observation()`.
4. Encola mediante `AgentEventLedgerBridge` y el sink LO-02.
5. Solo llama `acknowledge()` cuando el recibo local es `queued` o
   `duplicate`, y exige que se retire exactamente una observación.
6. Conserva sin ACK los conflictos y fallos para evitar pérdida silenciosa.

Criterio de aceptación: `queued_count + duplicate_count` coincide con las
observaciones reconocidas; `conflict_count` y `failed_count` quedan visibles.
`recorded_count` permanece en cero porque el Ledger central todavía no ha
confirmado la publicación.

### 11.4 Verificar Outbox antes de publicar

Inspeccionar los contadores de la Outbox con `get_stats()` o la herramienta
operativa autorizada de la aplicación. Revisar especialmente `pending`,
`delivered`, `failed` y `conflict`. No borrar filas para hacer desaparecer
un error. Investigar el `last_error`, corregir la causa y conservar la
identidad idempotente original al reintentar.

### 11.5 Recuperación manual y auditada de un evento failed

Un evento failed no vuelve a publicarse automáticamente al corregir
credenciales o configuración. La recuperación es una decisión explícita
del operador y solo se permite para una fila cuyo estado siga siendo
failed, sin ledger_event_id y sin lease activo.

Primero inspeccionar el identificador de Outbox y diagnosticar/corregir
la causa del rechazo. No recuperar un evento por el mero hecho de que
el Publisher haya dejado de mostrar errores.

Desde la raíz del repositorio, con el entorno virtual aprobado:

    cd /home/arki/AI-LAB-PR8-INTEGRATION/server
    VENV="/home/arki/.venvs/ia-lab-pr8"
    PYTHONPATH="$PWD" "$VENV/bin/python" -m app.publish_local_outbox --help

La recuperación local se ejecuta con un identificador de fila, operador
y motivo:

    PYTHONPATH="$PWD" "$VENV/bin/python" -m app.publish_local_outbox --recover-failed OUTBOX_ID --operator IDENTIFICADOR --reason "Motivo verificado de la recuperación"

Sustituir los valores de ejemplo por datos reales. No incluir secretos
en --reason. El comando no requiere IA_LAB_PUBLISH=true, no crea
un cliente HTTP y no publica; únicamente cambia una fila elegible
de failed a pending.

La operación registra operador, motivo, fecha y error previo en
local_event_outbox_recovery_audit. Conserva el payload, fingerprint,
productor, clave idempotente y contador de intentos. No admite filas
inexistentes, delivered, conflict ni filas con identidad central
ya asignada. Si devuelve RECOVERY_RESULT=not_recoverable, detenerse
e investigar; no editar SQLite manualmente.

Códigos de salida:
- 0: fila recuperada y reencolada; todavía no publicada.
- 3: fila inexistente o no elegible para recuperación.
- 2: error de configuración o SQLite.

Después de recuperar, verificar el estado pending y el registro de
auditoría. La publicación sigue sujeta a los controles de activación
de la sección 13 y no se habilita por este comando.

### 11.5 Publicar al Ledger central

Solo después de completar la lista de controles de la sección 13 se podrá
habilitar el CLI en un entorno expresamente autorizado. La publicación es
un proceso separado; no la inicia `main.py`, el Observer ni el servicio de
observaciones.

Para una ejecución puntual, usar `--once`. Para operación supervisada,
`--loop` con parada SIGINT/SIGTERM. No crear una unidad systemd ni una
política de reinicio automático hasta definir autenticación, secretos,
monitorización, límites de reintento, alertas y recuperación.

### 11.6 Interpretar el resultado

- `queued`: persistido localmente; aún no confirma el Ledger central.
- `duplicate`: identidad ya persistida con contenido equivalente; no crear
  una identidad nueva para repetir el intento.
- `delivered`: ACK central válido y estado local actualizado.
- `conflict`: misma identidad con contenido incompatible; requiere análisis,
  no regenerar la clave para ocultar el conflicto.
- `failed`: rechazo permanente o fallo que no se programa para reintento;
  inspeccionar causa antes de cualquier acción manual.
- `pending`: pendiente o reintento programado; no equivale a pérdida.

## 12. Procedimiento de pruebas y aceptación

Ejecutar desde `/home/arki/AI-LAB-PR8-INTEGRATION/server` con el entorno
virtual aprobado para el worktree:

    VENV="/home/arki/.venvs/ia-lab-pr8"
    PYTHONPATH="$PWD" "$VENV/bin/python" -m pytest -q app/agent_connectors/tests
    PYTHONPATH="$PWD" "$VENV/bin/python" -m pytest -q tests/test_local_observer.py tests/test_local_observer_publisher.py tests/test_observation_service.py tests/test_observations_api.py
    PYTHONPATH="$PWD" "$VENV/bin/python" -m pytest -q
    PYTHONPATH="$PWD" "$VENV/bin/python" -m compileall -q app tests

Los comandos anteriores ejecutan primero pruebas de conectores, luego
pruebas de Observer/Publisher/servicio/API y finalmente la suite completa.
La aceptación exige código de salida cero en todos los comandos. Registrar
la versión de Python, entorno virtual, commit probado, conteos de pruebas y
advertencias; no convertir una ejecución parcial en evidencia de suite
completa.

La prueba E2E T70.60 debe mantenerse en bases SQLite temporales y cubrir:

1. Evento nuevo: un registro central y Outbox `delivered`.
2. Repetición idéntica: mismo `event_id` central y sin segunda fila.
3. Misma identidad con contenido distinto: HTTP 409 y Outbox `conflict`.
4. ACK perdido después del commit central: reintento idempotente, mismo
   `event_id` y una sola fila central.

No apuntar estas pruebas al Ledger productivo. El resultado E2E ya registrado
es evidencia de comportamiento con bases temporales, no una certificación
de autenticación ni de despliegue.

## 13. Controles obligatorios y operaciones prohibidas

### Controles previos a cualquier publicación real

- Identificar el endpoint exacto y confirmar que corresponde al entorno
  previsto (desarrollo, staging o producción).
- Verificar que el endpoint Ledger desplegado utiliza el contrato Bearer implementado y que el mismo secreto se instala de forma segura en ambos procesos.
- El endpoint de ingestión exige `Authorization: Bearer` mediante dependencia FastAPI; el Publisher transmite el token configurado. El token se valida con comparación de tiempo constante. HTTP 401 representa credencial ausente/incorrecta y HTTP 503 representa secreto del Ledger ausente o inválido. La conectividad TLS no sustituye la autenticación.
- Definir un mecanismo aprobado de secretos, rotación coordinada y permisos; nunca incluir tokens en Git, argumentos de proceso, documentación ni logs.
- Probar autorización positiva y negativa contra un entorno no productivo.
- Verificar HTTPS/certificados para destinos remotos, DNS, firewall y egress. HTTP remoto debe rechazarse; HTTP loopback solo se admite en desarrollo/pruebas.
- Confirmar persistencia, backups, permisos, espacio en disco y separación
  de `IA_LAB_OUTBOX_DB` y `IA_LAB_MEMORY_DB`.
- Definir responsable operativo, supervisión, métricas, alertas, límites,
  retención, recuperación y procedimiento de parada.
- Probar `--once` con datos sintéticos y validar el ACK completo (`recorded`
  booleano true y `event_id` válido); probar también errores y reintentos.
- Aprobar formalmente el cambio de configuración y conservar evidencia.

### Prohibido mientras falte cualquiera de esos controles

- Prohibido establecer `IA_LAB_PUBLISH=true` contra producción.
- Prohibido iniciar `--loop` en producción o crear servicios systemd,
  cronjobs, watchdogs o reinicios automáticos.
- Prohibido almacenar credenciales en el repositorio, variables visibles
  en listados de procesos o archivos sin permisos adecuados.
- Prohibido tratar `queued`/`duplicate` como confirmación de registro central.
- Prohibido ACKear una observación LO-03 si la Outbox no confirmó
  `queued` o `duplicate`.
- Prohibido regenerar claves idempotentes para eludir `conflict`.
- Prohibido borrar o modificar manualmente filas pendientes/fallidas para
  maquillar métricas.
- Prohibido conectar pruebas automatizadas a datos o Ledger productivos.
- Prohibido afirmar que existe captura automática continua: el servicio
  declara `automatic_collection: false` y `automatic_scanning: false`.
- Prohibido fusionar a `main` o activar despliegues sin revisión y autorización.

## 14. Responsabilidades y diagnóstico inicial

| Síntoma | Interpretación inicial | Acción segura |
|---|---|---|
| Conector no saludable | Fuente LO-03 no disponible | No recolectar; revisar `health()` y logs del conector |
| `failed_count` mayor que cero | Normalización, sink o ACK falló | Conservar pendiente; inspeccionar error y corregir causa |
| `conflict_count` mayor que cero | Identidad idempotente con payload distinto | Investigar productor/evento; no regenerar clave |
| Outbox `pending` crece | Publisher apagado, Ledger inaccesible o reintentos | Revisar configuración, red y `next_attempt_at`; no activar a ciegas |
| HTTP 401 | Token ausente o incorrecto | Rechazo permanente; detener y corregir la configuración del secreto fuera de Git |
| HTTP 403 | Acceso denegado por política del servicio | Rechazo permanente; revisar permisos/política; no reintentar en bucle |
| HTTP 409 | Conflicto de idempotencia | Detener la corrección automática de ese evento y analizar payload |
| HTTP 429/5xx | Límite o fallo temporal | Respetar Retry-After/reintento y vigilar acumulación |
| HTTP 404/413/422 | Endpoint o payload rechazado | No repetir indefinidamente; corregir endpoint/esquema/tamaño |
| `lease_lost` | El proceso perdió la reclamación vigente | No forzar actualización; permitir que el lease expire y revisar concurrencia |

No se deben atribuir causas definitivas solo por el contador: conservar el
error, el identificador de evento y el contexto de ejecución para diagnosticar.

## 15. Continuación de desarrollo

1. Revisar PR #9 y los checks de GitHub sobre el HEAD exacto.
2. Verificar la instalación del secreto compartido y TLS en un entorno no productivo.
3. Ejecutar pruebas de integración contra ese Ledger desplegado, incluyendo credencial válida, ausente, incorrecta y política de acceso.
4. Definir observabilidad operativa del Publisher y recuperación del host.
5. Solo después, proponer activación controlada en un entorno no productivo.
6. Mantener `main` y producción fuera del alcance hasta aprobación explícita.

No modificar otros worktrees, ramas o PR ajenos a esta integración.

## 12. Límites de la evidencia

Las pruebas actuales demuestran el comportamiento local de publicación,
deduplicación, conflicto y recuperación ante pérdida de ACK.

No demuestran todavía:

- Validación de autenticación contra un servicio desplegado.
- Instalación y custodia del secreto en producción.
- Rendimiento bajo carga.
- Recuperación ante caída abrupta del host o corrupción de disco.
- Concurrencia multi-host a escala de producción.
- Observabilidad y alertas operativas de producción.

Estos puntos requieren pruebas específicas antes de declarar LO-02
apto para operación productiva.

---

**Regla de operación:** LO-01 observa; LO-03 normaliza y entrega observaciones
al sink; LO-02 persiste localmente y, bajo controles explícitos, publica.
El ACK al conector confirma Outbox local; el ACK del Ledger confirma entrega
central. Son dos confirmaciones distintas. Nunca asumir éxito por una
respuesta incompleta ni activar producción sin evidencia.


---

## Addendum — autenticación de servicio a servicio (implementada; despliegue pendiente)

**Este addendum y las correcciones de esta revisión prevalecen sobre las referencias anteriores que indicaban que no existía autenticación explícita en el código.** Se incorporó protección a nivel de ruta para el endpoint de ingestión y autenticación Bearer en el Publisher.

### Contrato implementado

- Secreto compartido: `IA_LAB_ACTIVITY_INGEST_TOKEN`.
- El secreto debe contener al menos 32 caracteres.
- Ledger: `POST /api/project-memory/activity-events` exige `Authorization: Bearer <token>`.
- Si el Ledger no tiene un secreto configurado con longitud mínima, responde HTTP 503 y no persiste el evento.
- Si falta el encabezado, el esquema no es Bearer o el token no coincide, responde HTTP 401.
- La comparación del token usa `hmac.compare_digest`.
- Publisher CLI: exige `IA_LAB_ACTIVITY_INGEST_TOKEN` antes de crear el Publisher y lo transmite en el encabezado Authorization.
- El token no forma parte del payload ni de la Outbox.

### Configuración

El mismo secreto debe instalarse de forma segura en el proceso Ledger y en el proceso Publisher. No escribirlo en Git, en este runbook, en comandos que queden en el historial del shell ni en logs. La generación, distribución, custodia y rotación del secreto deben resolverse mediante el gestor de secretos aprobado para el entorno.

La versión actual implementa un único secreto activo. La rotación requiere coordinar el cambio en ambos servicios; no hay ventana de doble token ni rotación sin interrupción implementada.

El Publisher continúa desactivado por defecto. No definir `IA_LAB_PUBLISH=true` ni iniciar `--once` o `--loop` contra un Ledger real como parte de esta validación.

### Evidencia y límites

Se añadieron pruebas de:
- Ledger sin secreto configurado: HTTP 503.
- Credencial ausente o incorrecta: HTTP 401.
- Credencial correcta: evento aceptado.
- Publisher transmite el Bearer token.
- CLI rechaza configuración sin secreto.
- HTTP 401/403 se clasifican como rechazos permanentes sin exponer el token.
- HTTP remoto se rechaza; HTTPS remoto y HTTP loopback se aceptan.

La CI del commit de integración debe completar frontend y backend antes de considerar validada esta modificación. Estas pruebas no acreditan la instalación real del secreto, la protección de la infraestructura, la rotación operativa ni una publicación en producción.
