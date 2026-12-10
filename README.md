# IA-LAB

Laboratorio independiente para inventario de modelos, gestión de GPU y runtimes, inferencia, entrenamiento, evaluación y evidencia reproducible.

## Aplicación

- `client/`: React + TypeScript + Vite. Cockpit de cinco paneles.
- `server/`: API FastAPI independiente para telemetría, descubrimiento de runtimes y enrutamiento de inferencia.
- `evaluation/`: harnesses y evaluación experimental.
- `inventory/`: inventario versionado de modelos.
- `runtime/`: scripts y configuración de motores.
- `experiments/`, `results/`: experimentos y resultados.

## Arranque de desarrollo

Terminal 1 — API:

```bash
cd server
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8001
```

Terminal 2 — frontend:

```bash
cd client
npm install
npm run dev
```

La API usa `IA_LAB_RUNTIMES_JSON` para registrar runtimes existentes. La configuración no inicia ni detiene servicios. La telemetría se obtiene mediante `nvidia-smi` y se identifica por UUID de GPU.

## Validación

```bash
cd client && npm run build && npm test
cd ../server && pip install -r requirements.txt pytest && PYTHONPATH=. pytest -q
```

No considerar una función operativa hasta contar con resultado de pruebas en el host de destino. No sumar VRAM de dispositivos diferentes. No hay dependencia funcional de ARKI o SICL.
