# Operación, endpoints y pruebas

## 1. Procesos

IA-LAB tiene dos procesos de desarrollo independientes:

| Proceso | Comando | Puerto |
|---|---|---:|
| Backend FastAPI | `uvicorn app.main:app --host 127.0.0.1 --port 8101` | 8101 |
| Frontend Vite | `npm run dev` | 5173 |

Los runtimes de inferencia son procesos externos y deben iniciarse por separado.

**Seguridad:** la API no implementa autenticación. Mantener el backend enlazado a loopback (`127.0.0.1`). No exponer el puerto 8101 a una red compartida o Internet. CORS no es un mecanismo de autenticación. Antes de cualquier exposición remota se requiere autenticación, autorización y una configuración de red/firewall explícita.

## 2. Comprobación de salud

```bash
curl -fsS http://127.0.0.1:8101/api/health
```

Respuesta esperada:

```json
{
  "status": "ok",
  "service": "ia-lab-api",
  "version": "0.1.0"
}
```

## 3. Endpoints principales

### Sistema y runtimes

- `GET /api/health`: estado de la API.
- `GET /api/system/gpus`: instantánea de telemetría GPU.
- `GET /api/runtimes`: consulta los runtimes configurados y su salud.
- `GET /api/models`: catálogo de modelos disponibles en runtimes saludables.
- `POST /api/chat/completions`: reenvío de una solicitud compatible con chat completions al runtime configurado.

### Memoria y observaciones

- `GET /api/observations/status`: estado del servicio de observación.
- `GET /api/observations/connectors`: conectores registrados.
- `POST /api/observations/connectors/{connector_id}/collect`: recolección explícita de un conector.
- `POST /api/observations/local-observer/scan`: escaneo local de solo lectura.
- `POST /api/observations/local-observer/persist`: escaneo y persistencia de eventos.
- El router de memoria de proyecto se registra desde `project_memory.py`; consultar sus rutas en el código o en `/docs` de FastAPI.

Documentación interactiva de la API: `http://127.0.0.1:8101/docs`.

## 4. Límites del servicio de observación

- No registra conectores automáticamente.
- No descubre agentes ni procesos externos.
- No ejecuta polling ni tareas en segundo plano.
- No escanea el repositorio al iniciar la API.
- La recolección de conectores exige una operación explícita.
- Los eventos se persisten individualmente; no asumir atomicidad de lote.
- Si una persistencia falla, la observación pendiente no debe darse por confirmada.

## 5. Pruebas frontend

Desde `client/`:

```bash
npm run build
npm test
```

`build` ejecuta TypeScript y Vite. `test` ejecuta Vitest en modo de una sola ejecución.

## 6. Pruebas backend

Desde `server/`:

```bash
source .venv/bin/activate
PYTHONPATH=. pytest -q tests
PYTHONPATH=. pytest -q app/agent_connectors/tests
python -m compileall -q app
```

La configuración `pytest.ini` declara `testpaths = tests`. Por ello, la suite `app/agent_connectors/tests` se ejecuta explícitamente por separado.

## 7. Diagnóstico

### API no responde

```bash
curl -v http://127.0.0.1:8101/api/health
```

Revisar la terminal donde se inició Uvicorn y confirmar que el puerto 8101 esté libre.

### No aparecen runtimes

```bash
curl -sS http://127.0.0.1:8101/api/runtimes
```

Verificar `IA_LAB_RUNTIMES_JSON`, la URL base, que el proceso externo esté activo y que responda en `/health` y `/v1/models`.

### No aparece telemetría NVIDIA

```bash
nvidia-smi
```

Si el comando falla, revisar el controlador NVIDIA y la disponibilidad de la herramienta en el entorno del backend.

### Observador local no configurado

Comprobar que `IA_LAB_OBSERVER_ROOT` esté exportada en el mismo entorno que inicia Uvicorn y que la ruta exista.

### Memoria no persiste

Comprobar `IA_LAB_MEMORY_DB`, permisos de escritura y que la ruta esté en almacenamiento duradero.

## 8. Evidencia y aceptación

No confundir:
- API saludable con runtime saludable.
- Runtime saludable con inferencia validada.
- UUID declarado con asignación GPU comprobada.
- Frontend compilado con integración funcional completa.
- Escaneo realizado con persistencia confirmada.

Registrar resultados de pruebas, entorno, fecha, commit y errores. Una función solo se considera verificada cuando existe evidencia de su ejecución en el entorno objetivo.
