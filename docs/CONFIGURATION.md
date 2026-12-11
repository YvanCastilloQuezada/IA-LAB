# Configuración de IA-LAB

## 1. Carga de variables

El backend lee variables mediante `os.getenv()`. No se encontró carga automática de `.env` ni una llamada a `load_dotenv`.

Configurar las variables en la terminal que inicia Uvicorn o en el gestor de servicios. No guardar secretos en Git.

## 2. Variables del backend

| Variable | Uso | Comportamiento |
|---|---|---|
| `IA_LAB_RUNTIMES_JSON` | Lista de runtimes existentes | Predeterminado `[]` |
| `IA_LAB_CORS_ORIGINS` | Orígenes permitidos por CORS | localhost y 127.0.0.1 en puerto 5173 |
| `IA_LAB_MEMORY_DB` | Ruta de la base SQLite de memoria y eventos | `server/data/project_memory.sqlite3` |
| `IA_LAB_OBSERVER_ROOT` | Directorio autorizado para el observador local | No configurado por defecto |

## 3. Runtimes

`IA_LAB_RUNTIMES_JSON` debe contener un array JSON. Cada entrada puede declarar:

- `id`: identificador del runtime.
- `label`: nombre visible.
- `base_url`: URL base HTTP o HTTPS.
- `gpu_uuid`: UUID de la GPU asociada, opcional.
- `enabled`: booleano; habilitado por defecto.

Ejemplo de estructura:

```json
[
  {
    "id": "runtime-local",
    "label": "Runtime local",
    "base_url": "http://127.0.0.1:11800",
    "gpu_uuid": "GPU-UUID-REAL",
    "enabled": true
  }
]
```

Exportar el JSON como una sola variable de entorno:

```bash
export IA_LAB_RUNTIMES_JSON='[{"id":"runtime-local","label":"Runtime local","base_url":"http://127.0.0.1:11800","gpu_uuid":"GPU-UUID-REAL","enabled":true}]'
```

Sustituir URL y UUID por valores reales. Consultar UUID disponibles con:

```bash
nvidia-smi --query-gpu=uuid,name --format=csv
```

La API prueba `/health` y `/v1/models` en el runtime. Un UUID declarado no demuestra por sí solo que el proceso esté utilizando esa GPU; la correlación requiere evidencia de telemetría.

## 4. CORS

Para el frontend local:

```bash
export IA_LAB_CORS_ORIGINS="http://localhost:5173,http://127.0.0.1:5173"
```

En despliegue, sustituir por los orígenes reales. No abrir CORS indiscriminadamente.

## 5. Frontend

`client/.env.example` documenta:

```bash
VITE_IA_LAB_API_URL=http://localhost:8101
```

Vite expone al frontend las variables con prefijo `VITE_`. No colocar secretos en variables `VITE_`, porque se incorporan al bundle del navegador.

## 6. Memoria SQLite

Por defecto, la base se crea en:

`server/data/project_memory.sqlite3`

Para usar otra ruta:

```bash
export IA_LAB_MEMORY_DB="/ruta/persistente/ia-lab/project_memory.sqlite3"
```

La aplicación crea el directorio padre cuando conecta. El volumen debe permitir escritura al usuario que ejecuta el backend. Excluir bases SQLite y archivos WAL/SHM del control de versiones.

## 7. Observador local

Para habilitar los endpoints de observación local:

```bash
export IA_LAB_OBSERVER_ROOT="/ruta/absoluta/al/repositorio"
```

La ruta debe existir y ser un directorio resoluble. El cliente no elige libremente la raíz en cada petición: la raíz se establece en la configuración del servidor.

El escaneo y la persistencia se ejecutan mediante peticiones explícitas. No hay escaneo automático ni polling.

## 8. Seguridad de configuración

- No subir `.env` ni credenciales.
- No exponer runtimes en interfaces de red sin controles apropiados.
- Limitar CORS a orígenes conocidos.
- Usar rutas persistentes con permisos mínimos.
- Verificar los UUID de GPU en el host donde corre el runtime.
