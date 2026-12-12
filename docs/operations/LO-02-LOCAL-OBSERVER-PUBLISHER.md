# LO-02 — Local Observer Publisher

**Proyecto:** IA-LAB
**Fase:** LO-02 — Persistencia local y publicación controlada de eventos
**Rama de integración:** `integration/local-observer-publisher`
**Commit de implementación:** `98a30b4056a8d0f5ff16e49d2eb00a7c133194da`
**Estado:** Implementado y validado localmente. Publicación remota pendiente.
**Principio operativo:** CERO DEUDA. No publicar ni activar componentes sin evidencia.

---

## 1. Propósito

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

### Observer y SQLite Sink

Capturan observaciones y las convierten en eventos estructurados.

No deben escribir directamente en el Activity Ledger central.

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
| Error permanente (404, 413, 422) | Error no recuperable | `failed` |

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
- `IA_LAB_MEMORY_DB`: base de datos de memoria y Activity Ledger central.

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

1. La autenticación exigida por el endpoint central.
2. El mecanismo de suministro y protección de credenciales.
3. La URL base del Ledger del entorno correspondiente.
4. Los permisos de red y acceso.
5. La política de reintentos y supervisión.
6. La separación efectiva entre las bases SQLite.
7. El procedimiento de parada y recuperación.

La implementación validada no demuestra por sí sola que el entorno
de despliegue tenga autenticación correctamente configurada.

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
| `IA_LAB_LEDGER_URL` | Sin valor | Obligatoria cuando se habilita |
| `IA_LAB_OUTBOX_DB` | Ruta interna de Outbox | Ruta SQLite; si no se define, se usa la ruta predeterminada del módulo |
| `IA_LAB_PUBLISH_BATCH_SIZE` | `25` | Entero positivo; el Publisher admite máximo 1000 |
| `IA_LAB_PUBLISH_TIMEOUT_SECONDS` | `20` | Número positivo y finito |
| `IA_LAB_PUBLISH_LEASE_SECONDS` | `60` | Entero positivo; máximo 3600 y mayor que el timeout |
| `IA_LAB_PUBLISH_INTERVAL_SECONDS` | `5` | Número positivo y finito |

El Publisher construye el endpoint añadiendo
`/api/project-memory/activity-events` a la URL base configurada.
La URL debe utilizar HTTP o HTTPS.

El lease debe ser estrictamente mayor que el timeout HTTP.
El tamaño del lote y el lease tienen límites superiores validados
por el constructor del Publisher.

`IA_LAB_OUTBOX_DB` debe apuntar a una base local independiente
de `IA_LAB_MEMORY_DB`. Si se omite, SQLiteEventOutbox utiliza
su ruta predeterminada en
`server/data/local_event_outbox.sqlite3`.

Estas variables describen la configuración implementada. No implican
que la autenticación del endpoint central esté resuelta.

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

Para habilitar la ejecución, el CLI exige `IA_LAB_PUBLISH=true` y
`IA_LAB_LEDGER_URL`. También admite los parámetros de lote, timeout,
lease e intervalo documentados en esta sección.

IMPORTANTE: el código inspeccionado no implementa configuración explícita
de autenticación HTTP. El mecanismo de autenticación exigido por el
servicio central sigue sin verificarse. No habilitar publicación contra
producción hasta resolver y probar ese contrato.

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

## 10. Estado de Git y publicación remota

En la verificación T70.63:

- Rama local: `integration/local-observer-publisher`.
- HEAD local: `98a30b4056a8d0f5ff16e49d2eb00a7c133194da`.
- Rama remota con el mismo nombre: no encontrada.
- El tracking local aparece asociado a `origin/feat/project-memory-roadmap`.

Esta asociación es heredada y debe corregirse al publicar la rama.

No interpretar el indicador de adelanto de Git como prueba de publicación.
No hacer push forzado ni reescribir la historia de la rama.

## 11. Procedimiento de continuación

Antes de continuar:

1. Confirmar que el árbol de trabajo está limpio.
2. Verificar el HEAD y la rama activa.
3. Verificar el remoto y la existencia de la rama destino.
4. Corregir el tracking de la rama de integración cuando corresponda.
5. Publicar la rama mediante un push normal, sin force.
6. Abrir una revisión independiente del cambio.
7. Verificar autenticación y configuración de despliegue.
8. Ejecutar pruebas en el entorno de destino.
9. Mantener desactivado el Publisher hasta completar los controles.

No hacer merge a `main` sin autorización explícita.

No modificar otros worktrees, ramas o PR ajenos a esta integración.

## 12. Límites de la evidencia

Las pruebas actuales demuestran el comportamiento local de publicación,
deduplicación, conflicto y recuperación ante pérdida de ACK.

No demuestran todavía:

- Autenticación real contra un servicio desplegado.
- Seguridad de credenciales en producción.
- Rendimiento bajo carga.
- Recuperación ante caída abrupta del host o corrupción de disco.
- Concurrencia multi-host a escala de producción.
- Observabilidad y alertas operativas de producción.

Estos puntos requieren pruebas específicas antes de declarar LO-02
apto para operación productiva.

---

**Regla de operación:** primero persistir localmente, después publicar,
validar el ACK y solo entonces marcar como entregado. Nunca asumir éxito
por una respuesta incompleta. Nunca activar producción sin evidencia.
