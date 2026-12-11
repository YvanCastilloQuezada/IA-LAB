# Entorno y dependencias

## 1. Entorno observado

En una inspección del entorno de desarrollo se reportaron:

| Componente | Versión observada |
|---|---:|
| Python | 3.14.4 |
| Node.js | 22.22.1 |
| npm | 9.2.0 |

Estos valores describen una máquina en una fecha concreta. No constituyen por sí mismos una matriz oficial de compatibilidad.

## 2. Requisitos declarados por el frontend

`client/README.md` declara:

- Node.js 20.19+ o 22.12+.
- npm 10+.

La versión observada de npm (9.2.0) no satisface el requisito declarado. Antes de validar el frontend en ese entorno, actualizar npm a una versión compatible y volver a ejecutar build y tests.

## 3. Dependencias del backend

Declaradas en `server/requirements.txt`:

| Paquete | Rango declarado | Uso |
|---|---|---|
| fastapi | >=0.115,<1 | API HTTP |
| uvicorn[standard] | >=0.30,<1 | Servidor ASGI |
| httpx | >=0.27,<1 | Cliente HTTP para consultar runtimes |
| pydantic | >=2.8,<3 | Validación de contratos y datos |

Las pruebas usan pytest. El archivo `requirements.txt` no declara actualmente una dependencia de desarrollo separada para pytest.

## 4. Dependencias del frontend

Declaradas en `client/package.json`:

Dependencias de ejecución:
- `react` ^18.3.1
- `react-dom` ^18.3.1
- `lucide-react` ^0.468.0

Dependencias de desarrollo:
- `@testing-library/jest-dom` ^6.6.3
- `@testing-library/react` ^16.1.0
- `@testing-library/user-event` ^14.5.2
- `@types/react` ^18.3.18
- `@types/react-dom` ^18.3.5
- `@vitejs/plugin-react` ^4.3.4
- `jsdom` ^25.0.1
- `typescript` ^5.7.3
- `vite` ^6.0.7
- `vitest` ^2.1.8

## 5. GPU y runtimes

La consulta de telemetría NVIDIA depende de `nvidia-smi`. La API identifica dispositivos mediante UUID. No se debe asumir que el índice CUDA coincide con el orden mostrado por `nvidia-smi`.

Los motores de inferencia son procesos externos. IA-LAB consulta sus endpoints configurados; no los instala ni administra.

## 6. Reproducibilidad y versiones

En la inspección T68-R15-J no se encontraron:
- `package-lock.json`, `npm-shrinkwrap.json`, `pnpm-lock.yaml` o `yarn.lock`.
- `pyproject.toml`, `Pipfile.lock` o `poetry.lock`.
- `.python-version` o `.nvmrc`.

Los rangos declarados permiten que el resolvedor instale versiones posteriores dentro de esos rangos. Para reproducir exactamente una instalación se deben incorporar y mantener archivos de bloqueo. No usar una salida puntual de `pip freeze` como sustituto de un lockfile del proyecto.
