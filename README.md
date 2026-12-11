# IA-LAB

Laboratorio independiente para inventario y gestión de modelos, telemetría GPU, conexión con runtimes, inferencia, evaluación, memoria de proyecto y registro de observaciones.

## Componentes

- `client/`: frontend React 18, TypeScript y Vite.
- `server/`: API FastAPI, telemetría GPU, catálogo de runtimes, inferencia y memoria SQLite.
- `evaluation/`: harnesses y evaluación experimental.
- `inventory/`: inventario versionado de modelos.
- `runtime/`: scripts y configuración de motores.
- `experiments/`, `results/`: experimentos y resultados.
- `datasets/`, `benchmarks/`, `calibration/`: datos, benchmarks y calibración.
- `docs/`: documentación de instalación, entorno, configuración y operación.

IA-LAB es independiente de ARKI y SICL. No requiere que esos proyectos estén instalados para ejecutar su API y frontend.

## Requisitos conocidos

- Ubuntu/Linux.
- Python: entorno de desarrollo verificado con Python 3.14.4. El proyecto todavía no declara una versión mínima oficial.
- Node.js: el frontend declara Node 20.19+ o 22.12+.
- npm: el frontend declara npm 10+.
- NVIDIA: `nvidia-smi` debe estar disponible para consultar telemetría NVIDIA. La API debe poder arrancar sin asumir que existe una GPU.
- Runtimes de inferencia: opcionales; deben estar iniciados por separado.

Consulta:
- [Instalación](docs/INSTALLATION.md)
- [Entorno y dependencias](docs/ENVIRONMENT.md)
- [Configuración](docs/CONFIGURATION.md)
- [Operación y pruebas](docs/OPERATIONS.md)

## Inicio rápido

### API

```bash
cd server
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export IA_LAB_CORS_ORIGINS="http://localhost:5173,http://127.0.0.1:5173"
uvicorn app.main:app --host 127.0.0.1 --port 8101
```

**Seguridad:** la API actual no implementa autenticación. Mantenerla enlazada a `127.0.0.1` para uso local. No cambiar a `0.0.0.0`, publicarla ni ponerla detrás de un proxy accesible desde la red sin incorporar antes autenticación y controles de acceso. CORS no sustituye autenticación y no bloquea clientes HTTP que no sean navegadores.

### Frontend

En otra terminal:

```bash
cd client
npm install
npm run dev
```

Frontend: `http://localhost:5173`
API: `http://localhost:8101`
Salud API: `http://localhost:8101/api/health`

## Límites operativos

- La API consulta runtimes existentes; no inicia, detiene ni reconfigura sus procesos.
- Los runtimes se declaran mediante `IA_LAB_RUNTIMES_JSON`.
- La asociación GPU se declara mediante UUID; no se deben sumar VRAM de GPU diferentes.
- La telemetría GPU es una instantánea, no un histórico.
- La observación local requiere configurar `IA_LAB_OBSERVER_ROOT` y se ejecuta mediante petición explícita.
- No hay recolección automática, escaneo automático ni descubrimiento automático de conectores.
- La persistencia SQLite debe ubicarse en almacenamiento duradero en despliegues donde los datos deban sobrevivir reinicios o reemplazos del entorno.
- El frontend no debe considerarse funcionalmente conectado a todas las capacidades del backend solo por compilar correctamente.

## Validación

Frontend:

```bash
cd client
npm run build
npm test
```

Backend, desde `server/`:

```bash
PYTHONPATH=. pytest -q tests
PYTHONPATH=. pytest -q app/agent_connectors/tests
python -m compileall -q app
```

La documentación de pruebas y límites está en [OPERATIONS.md](docs/OPERATIONS.md).

## Estado de evidencia

Una función solo debe considerarse operativa cuando haya evidencia de ejecución y pruebas en el entorno objetivo. La compilación o la existencia de una interfaz no demuestra por sí sola que una integración externa funcione.
