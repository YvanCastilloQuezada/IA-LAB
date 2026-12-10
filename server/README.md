# IA-LAB API

API propia para telemetría de GPU, descubrimiento de runtimes y enrutamiento de inferencia. No inicia, detiene ni reconfigura procesos de runtime.

## Instalación

```bash
cd server
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Exporta `IA_LAB_RUNTIMES_JSON` desde tu gestor de servicios o carga las variables con tu mecanismo de entorno. No publiques credenciales ni direcciones privadas innecesarias.

## Arranque

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8101
```

## Endpoints

- `GET /api/health`
- `GET /api/system/gpus` — consulta puntual a `nvidia-smi`, indexa por UUID.
- `GET /api/runtimes` — prueba `/health` y `/v1/models` de cada runtime configurado.
- `GET /api/models` — catálogo derivado de los runtimes saludables.
- `POST /api/chat/completions` — reenvío compatible con API OpenAI a un runtime elegido.

La API no combina VRAM entre GPU. La telemetría es una instantánea, no un histórico. La persistencia de experimentos y memoria se implementará en módulos separados.
