# Instalación de IA-LAB en Ubuntu

## 1. Alcance

Esta guía instala el backend y el frontend de IA-LAB en un entorno de desarrollo. No instala motores de inferencia ni configura servicios GPU externos.

## 2. Requisitos previos

- Ubuntu con acceso a terminal.
- Python 3 y soporte para `venv`.
- Node.js y npm compatibles con `client/README.md`.
- Git.
- Para telemetría NVIDIA: controlador instalado y comando `nvidia-smi` disponible.

Verificar herramientas:

```bash
python3 --version
python3 -m venv --help
node --version
npm --version
git --version
nvidia-smi
```

`nvidia-smi` puede no estar disponible en equipos sin GPU NVIDIA. Esto debe tratarse como una capacidad no disponible, no como evidencia de una GPU.

## 3. Obtener el repositorio

Si todavía no existe una copia local:

```bash
git clone https://github.com/YvanCastilloQuezada/IA-LAB
cd IA-LAB
```

Si ya existe:

```bash
cd /ruta/al/IA-LAB
git status
```

No ejecutar una instalación encima de una copia con cambios locales sin revisar primero su estado.

## 4. Instalar el backend

```bash
cd server
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Las dependencias declaradas están en `server/requirements.txt`. Actualmente son rangos de versión, no versiones fijadas mediante un lockfile.

## 5. Configurar el backend

El archivo `server/.env.example` es una plantilla de referencia. El código actual usa `os.getenv()` y no carga automáticamente archivos `.env`.

Por tanto, las variables deben exportarse en el entorno de la terminal o declararse en el gestor de servicios que ejecute Uvicorn.

Ejemplo mínimo:

```bash
export IA_LAB_CORS_ORIGINS="http://localhost:5173,http://127.0.0.1:5173"
```

Las variables adicionales están documentadas en `CONFIGURATION.md`.

## 6. Iniciar el backend de forma local y segura

Desde `server/`, con el entorno virtual activado:

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8101
```

La API queda disponible en `http://127.0.0.1:8101`.

Comprobar salud desde otra terminal:

```bash
curl -fsS http://127.0.0.1:8101/api/health
```

**Límite de seguridad actual:** la API no implementa autenticación. No enlazarla a `0.0.0.0`, no publicarla en Internet ni exponerla a una red compartida mediante un proxy sin incorporar primero autenticación y controles de acceso. CORS solo restringe solicitudes de navegadores; no autentica usuarios ni bloquea clientes HTTP arbitrarios.

## 7. Instalar e iniciar el frontend

En otra terminal:

```bash
cd client
npm install
npm run dev
```

Vite escucha en `0.0.0.0:5173` para permitir acceso desde la red local. Acceso local: `http://localhost:5173`.

La URL de API del frontend se configura mediante `VITE_IA_LAB_API_URL`. Ver `CONFIGURATION.md`.

## 8. Persistencia

La memoria y el registro de actividad usan SQLite. El valor predeterminado de la base de datos está bajo `server/data/`. Para conservar datos en despliegues efímeros, configurar `IA_LAB_MEMORY_DB` hacia un volumen persistente.

## 9. Instalación reproducible

En el estado documentado no se encontró `package-lock.json` ni un lockfile Python. `npm install` y `pip install -r requirements.txt` pueden resolver versiones distintas en fechas diferentes.

No declarar una instalación reproducible hasta incorporar y mantener archivos de bloqueo versionados.
