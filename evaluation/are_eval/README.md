# ARE-EVAL integrado en IA-LAB

Transplante del motor ARE-EVAL procedente de `ARE-AI-MODEL-LAB-C5.1-GIT`.

Los módulos y pruebas se conservan dentro de este repositorio. No requieren importar código desde el repositorio fuente.

Ejecución de pruebas desde este directorio:

```bash
PYTHONPATH="$PWD:$PWD/engine" python -m pytest -q tests
```

La evidencia de procedencia y el resultado inicial están en `transplant-manifest.json`.
