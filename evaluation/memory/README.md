# Memoria a Largo Plazo (RAG) para IA-LAB

Este módulo integra la memoria persistente desarrollada en ARE (VecRecall + Nomic + SQLite).

## Uso

```python
from evaluation.memory import AREMemory

memory = AREMemory(
    db_path=".ai-lab-memory",
    authorized_roots=["/home/arki/IA-LAB-WORK"]
)
memory.set_anchor(
    objective="Evaluar modelos de IA para seleccionar el mejor para tareas de recuperación",
    constraints=["Usar solo las baterías oficiales", "No modificar los repositorios fuente"]
)
context = memory.build_anchored_context("¿Qué modelo es mejor para genealogía de código?")
```

## Capas de endurecimiento

1. Validación de raíces autorizadas.
2. Límite absoluto de 32k tokens.
3. Sanitización de inyección de prompt.
4. Lock de SQLite para evitar corrupción.
5. Filtro de extensiones permitidas.
