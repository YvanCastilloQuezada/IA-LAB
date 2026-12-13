from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field, model_validator

router = APIRouter(prefix="/api/project-memory", tags=["project-memory"])

MODULES: list[dict[str, Any]] = [
    {"id":"dashboard","title":"Dashboard","description":"Vista general del laboratorio, estado global y acceso al trabajo activo.","sections":[{"id":"overview","title":"Laboratorio central","description":"Resumen del estado y la actividad general.","tasks":["Definir indicadores globales","Consolidar estado de módulos","Identificar bloqueos prioritarios"]}]},
    {"id":"model-lab","title":"Model Lab","description":"Catálogo, integridad, compatibilidad y despliegue de modelos locales.","sections":[{"id":"catalog","title":"Model Catalog","description":"Inventario de modelos y metadatos verificables.","tasks":["Catálogo y fichas técnicas","Arquitectura y contexto","Formato y cuantización","Origen y licencia"]},{"id":"artifacts","title":"Artifacts & Integrity","description":"Integridad y trazabilidad de archivos de modelos.","tasks":["Rutas y almacenamiento","SHA-256","Duplicados","Estado de descarga"]},{"id":"versions","title":"Versions & Checkpoints","description":"Versiones, variantes y checkpoints.","tasks":["Versiones y revisiones","Checkpoints y adaptadores","Relaciones base-derivado","Historial"]},{"id":"compatibility","title":"Hardware Compatibility","description":"Compatibilidad de modelos con recursos disponibles.","tasks":["Requisitos de VRAM","Compatibilidad GPU/CPU","Contexto y cuantización","Preflight"]},{"id":"deployment","title":"Model Deployment","description":"Preparación y validación de modelos en runtimes.","tasks":["Selección de artefacto","Destino runtime","Parámetros de carga","Validación posterior"]}]},
    {"id":"training","title":"Training & Fine-Tuning","description":"Datos, preparación, ajuste fino, trabajos y exportación de modelos.","sections":[{"id":"datasets","title":"Datasets","description":"Registro y preparación de datos.","tasks":["Importación","Procedencia y licencias","Limpieza y deduplicación","Versionado"]},{"id":"preflight","title":"Training Preflight","description":"Validaciones previas al entrenamiento.","tasks":["Dataset","Modelo y tokenizer","Estimación de recursos","Dependencias"]},{"id":"methods","title":"Fine-Tuning Methods","description":"Métodos y parámetros de ajuste.","tasks":["LoRA y QLoRA","Full fine-tuning","Hiperparámetros","Precisión y optimizador"]},{"id":"jobs","title":"Training Jobs","description":"Ejecución y seguimiento de trabajos.","tasks":["Cola y estados","Logs y métricas","Pausa y reanudación","Recuperación de errores"]},{"id":"checkpoints","title":"Checkpoints & Export","description":"Validación y exportación de resultados.","tasks":["Guardar checkpoints","Evaluación intermedia","Exportación","Registro de derivados"]}]},
    {"id":"gpu-runtime","title":"GPU & Runtime","description":"Telemetría, configuración y optimización de GPU y motores de inferencia.","sections":[{"id":"gpu-monitor","title":"GPU Monitor","description":"Telemetría por GPU física identificada por UUID.","tasks":["Identidad y UUID","VRAM","Temperatura y utilización","Procesos compute"]},{"id":"gpu-configuration","title":"GPU Configuration","description":"Parámetros de recursos y ejecución.","tasks":["GPU Layers y Offload","Context, Batch y Micro-batch","KV Cache","Flash Attention"]},{"id":"memory-rag","title":"Memory & RAG","description":"Memoria contextual y recuperación aumentada.","tasks":["Embeddings","Chunking","Top-K y umbrales","Reranking y presupuesto"]},{"id":"generation-optimization","title":"Generation Optimization","description":"Parámetros y rendimiento de generación.","tasks":["Temperature y sampling","Repeat Penalty y Max Tokens","Threads y CPU MoE","Tokens/s y latencia"]},{"id":"auto-optimizer","title":"Auto Optimizer","description":"Exploración controlada de configuraciones.","tasks":["Diagnóstico","Exploración de parámetros","Restricciones de seguridad","Comparación"]},{"id":"profiles-calibration","title":"Profiles & Calibration","description":"Perfiles reproducibles y calibración.","tasks":["Guardar perfiles","Versionar y restaurar","Calibrar por GPU/runtime","Hash de configuración"]},{"id":"multi-objective","title":"Multi-objective Optimization","description":"Optimización multiobjetivo con restricciones.","tasks":["Tokens/s y latencia","VRAM y contexto","Calidad y estabilidad","Frontera de Pareto"]}]},
    {"id":"evaluation","title":"Evaluation Engine","description":"Baterías, protocolos, ejecuciones, análisis y regresión de modelos.","sections":[{"id":"batteries","title":"Batteries & Datasets","description":"Baterías versionadas y cobertura.","tasks":["Catálogo","Preguntas y etiquetas","Hash y versiones","Cobertura"]},{"id":"protocols","title":"Protocols & Rubrics","description":"Protocolos y criterios de puntuación.","tasks":["Dimensiones","Rúbricas","Reglas de ejecución","Criterios de validez"]},{"id":"execution","title":"Evaluation Runs","description":"Ejecución reproducible.","tasks":["Modelo y parámetros","Límites de contexto/tokens","Progreso y errores","Reanudación"]},{"id":"results","title":"Results & Analysis","description":"Análisis de resultados.","tasks":["Puntuaciones","Respuestas y trazas","Comparación","Análisis de fallos"]},{"id":"regression","title":"Regression","description":"Regresión y aceptación.","tasks":["Baseline","Detección de regresiones","Umbrales","Aprobación/rechazo"]}]},
    {"id":"memory","title":"Memory Lab","description":"Fuentes, ingestión, recuperación semántica y evaluación de memoria contextual.","sections":[{"id":"sources","title":"Sources & Collections","description":"Fuentes y colecciones de conocimiento.","tasks":["Archivos admitidos","Colecciones","Procedencia y permisos","Versionado"]},{"id":"ingestion","title":"Ingestion & Chunking","description":"Preparación e indexación documental.","tasks":["Extracción","Normalización","Chunking","Errores y reindexación"]},{"id":"retrieval","title":"Retrieval Strategies","description":"Búsqueda semántica e híbrida.","tasks":["Embeddings y vector store","Búsqueda híbrida","Top-K","Reranking"]},{"id":"continuity","title":"Continuity & Memory","description":"Continuidad de contexto entre sesiones.","tasks":["Memoria de trabajo","Normalización y deduplicación","Continuidad","Retención"]},{"id":"memory-tests","title":"Memory Evaluation","description":"Evaluación de recuperación y grounding.","tasks":["Recall y precision","Pertinencia","Continuidad","Fallos"]}]},
    {"id":"experiments","title":"Experiment Management","description":"Registro, diseño, campañas, ejecuciones y comparación experimental.","sections":[{"id":"registry","title":"Experiment Registry","description":"Registro y ciclo de vida de experimentos.","tasks":["Alta y descripción","Objetivo e hipótesis","Etiquetas","Estado"]},{"id":"campaigns","title":"Campaigns","description":"Campañas y snapshots reproducibles.","tasks":["Campañas","Snapshot","Configuración inmutable","Reanudación"]},{"id":"design","title":"Experiment Design","description":"Diseño de comparaciones controladas.","tasks":["Variables","Baseline y A/B","Repeticiones","Criterios"]},{"id":"tracking","title":"Runs & Tracking","description":"Seguimiento de ejecuciones.","tasks":["Runs","Parámetros efectivos","Logs y artefactos","Relación hardware/modelo"]},{"id":"comparison","title":"Compare & Regressions","description":"Comparación y regresiones.","tasks":["Comparación","Diferencias","Tendencias","Reproducibilidad"]}]},
    {"id":"benchmark","title":"Benchmark & Evidence","description":"Rendimiento, recursos, calidad y paquetes de evidencia reproducibles.","sections":[{"id":"performance","title":"Performance Benchmark","description":"Rendimiento de inferencia.","tasks":["Tokens/s","TTFT","Latencia","Throughput"]},{"id":"resources","title":"Resource Benchmark","description":"Consumo de recursos.","tasks":["VRAM y RAM","GPU/CPU","Temperatura y potencia","Estabilidad"]},{"id":"quality","title":"Quality Benchmark","description":"Calidad de resultados.","tasks":["Exactitud","Consistencia","Calidad por dimensión","Trade-off"]},{"id":"suites","title":"Benchmark Suites","description":"Suites repetibles.","tasks":["Perfiles de carga","Prompts","Concurrencia","Repeticiones"]},{"id":"evidence","title":"Evidence Packages","description":"Evidencia reproducible.","tasks":["Manifiestos y hashes","Logs originales","Entorno y versiones","Informe"]}]},
    {"id":"integration","title":"IA-ARE Integration","description":"Contratos, artefactos aprobados, integridad y entregas hacia IA-ARE.","sections":[{"id":"contracts","title":"Exchange Contracts","description":"Contratos de intercambio.","tasks":["Esquemas","Versionado","Validación","Compatibilidad"]},{"id":"artifacts","title":"Approved Artifacts","description":"Artefactos autorizados.","tasks":["Modelos aprobados","Evidencias","Hashes","Exclusiones"]},{"id":"validation","title":"Integrity Validation","description":"Validación de integridad.","tasks":["Esquemas","SHA-256","Aceptación","Incidencias"]},{"id":"delivery","title":"Delivery & Audit","description":"Trazabilidad de entregas.","tasks":["Paquetes","Recepción","Historial","Rechazo y reintento"]}]},
]

class ItemUpdate(BaseModel):
    status: str | None = None
    notes: str | None = None
    next_action: str | None = None
    evidence: list[str] | None = None
    decision: str | None = None
    objective: str | None = None
    work_description: str | None = None
    expected_outcome: str | None = None
    acceptance_criteria: list[str] | None = None
    maturity: str | None = None
    owner_type: str | None = None
    owner_id: str | None = None
    priority: int | None = None
    planned_start: str | None = None
    planned_finish: str | None = None
    duration_days: int | None = None
    actual_start: str | None = None
    actual_finish: str | None = None
    dependencies: list[str] | None = None
    milestone: bool | None = None

class ScheduleBaselineCreate(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    note: str = Field(default="", max_length=1000)


class ActivityEventInput(BaseModel):
    # Contrato común: conservar la compatibilidad histórica de V1.
    schema_version: int = Field(default=1, ge=1, le=2)
    event_type: str
    source: str
    summary: str
    work_item_id: str | None = None
    actor_type: str = "unknown"
    actor_id: str | None = None
    session_id: str | None = None
    runtime_id: str | None = None
    model_id: str | None = None
    process_pid: int | None = None
    gpu_uuid: str | None = None
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    payload: dict[str, Any] = Field(default_factory=dict)

    # Campos exclusivos de V2. Se mantienen sin restricciones globales
    # para que no alteren la interpretación de solicitudes V1.
    producer_id: str | None = None
    source_instance_id: str | None = None
    idempotency_key: str | None = None
    correlation_id: str | None = None
    parent_event_id: str | None = None
    tool_name: str | None = None
    tool_invocation_id: str | None = None
    repository: str | None = None
    branch: str | None = None
    git_head: str | None = None
    file_path: str | None = None
    change_kind: str | None = None
    before_sha256: str | None = None
    after_sha256: str | None = None
    redaction_status: str = "not_assessed"

    @model_validator(mode="before")
    @classmethod
    def discard_v2_fields_for_v1(cls, value):
        if not isinstance(value, dict):
            return value

        data = dict(value)
        version = data.get("schema_version", 1)
        if version in (1, "1"):
            for name in (
                "producer_id", "source_instance_id", "idempotency_key",
                "correlation_id", "parent_event_id", "tool_name",
                "tool_invocation_id", "repository", "branch", "git_head",
                "file_path", "change_kind", "before_sha256",
                "after_sha256", "redaction_status",
            ):
                data.pop(name, None)
        return data

    @model_validator(mode="after")
    def validate_v2_contract(self):
        if self.schema_version != 2:
            return self

        limits = {
            "event_type": 100,
            "source": 100,
            "summary": 2000,
            "producer_id": 200,
            "source_instance_id": 200,
            "idempotency_key": 255,
            "correlation_id": 255,
            "parent_event_id": 36,
            "tool_name": 200,
            "tool_invocation_id": 255,
            "repository": 500,
            "branch": 500,
            "git_head": 64,
            "file_path": 2000,
            "change_kind": 50,
            "redaction_status": 50,
        }

        for name, maximum in limits.items():
            value = getattr(self, name)
            if name in ("event_type", "source", "summary"):
                if not value or len(value) > maximum:
                    raise ValueError(f"{name} debe tener entre 1 y {maximum} caracteres")
            elif value is not None and len(value) > maximum:
                raise ValueError(f"{name} supera el máximo de {maximum} caracteres")

        for name in ("producer_id", "idempotency_key"):
            value = getattr(self, name)
            if value is not None and (
                not value.strip() or value != value.strip()
            ):
                raise ValueError(
                    f"{name} no puede estar vacío ni contener espacios exteriores"
                )

        if self.git_head is not None:
            value = self.git_head
            if (
                len(value) not in (40, 64)
                or any(c not in "0123456789abcdefABCDEF" for c in value)
            ):
                raise ValueError(
                    "git_head debe ser un SHA hexadecimal de 40 o 64 caracteres"
                )

        if self.process_pid is not None and self.process_pid <= 0:
            raise ValueError("process_pid debe ser mayor que cero en V2")

        for name in ("before_sha256", "after_sha256"):
            value = getattr(self, name)
            if value is not None:
                if len(value) != 64 or any(c not in "0123456789abcdefABCDEF" for c in value):
                    raise ValueError(f"{name} debe contener 64 caracteres hexadecimales")

        return self


MAX_ACTIVITY_EVENT_BYTES = 64 * 1024


def activity_event_canonical_json(event: ActivityEventInput) -> str:
    return json.dumps(
        event.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def activity_event_fingerprint(event: ActivityEventInput) -> str:
    import hashlib
    canonical = activity_event_canonical_json(event).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def stored_activity_event_fingerprint(row: sqlite3.Row) -> str:
    data = dict(row)
    payload_json = data.pop("payload_json", "{}")
    data.pop("id", None)
    data.pop("event_id", None)
    data.pop("created_at", None)
    data["payload"] = json.loads(payload_json)

    model_fields = ActivityEventInput.model_fields
    normalized = {
        name: data[name]
        for name in model_fields
        if name in data
    }
    event = ActivityEventInput.model_validate(normalized)
    return activity_event_fingerprint(event)


def validate_activity_file_path(value: str | None) -> None:
    if value is None:
        return

    import ntpath

    if "\x00" in value:
        raise HTTPException(
            status_code=422,
            detail="file_path no puede contener caracteres NUL",
        )

    normalized = value.replace("\\", "/")
    drive, _ = ntpath.splitdrive(value)

    if (
        drive
        or value.startswith(("/", "\\"))
        or normalized.startswith("//")
        or ".." in normalized.split("/")
    ):
        raise HTTPException(
            status_code=422,
            detail="file_path debe ser una ruta relativa sin traversal",
        )


def validate_schedule_update(
    db: sqlite3.Connection,
    item_id: str,
    merged: dict[str, Any],
    changed_fields: set[str],
) -> None:
    date_fields = ("planned_start", "planned_finish", "actual_start", "actual_finish")
    parsed: dict[str, date | None] = {}
    for field in date_fields:
        value = merged.get(field) or ""
        if field not in changed_fields and not value:
            parsed[field] = None
            continue
        if not value:
            parsed[field] = None
            continue
        try:
            parsed[field] = date.fromisoformat(value)
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=422,
                detail=f"{field} debe tener formato ISO YYYY-MM-DD",
            ) from exc

    for start_field, finish_field, label in (
        ("planned_start", "planned_finish", "planificado"),
        ("actual_start", "actual_finish", "real"),
    ):
        start, finish = parsed[start_field], parsed[finish_field]
        if start and finish and finish < start:
            raise HTTPException(
                status_code=422,
                detail=f"La fecha de fin {label} no puede ser anterior a la fecha de inicio",
            )

    if "dependencies" not in changed_fields:
        return

    dependencies = merged.get("dependencies") or []
    if len(dependencies) != len(set(dependencies)):
        raise HTTPException(status_code=422, detail="Las dependencias no pueden repetirse")
    if item_id in dependencies:
        raise HTTPException(status_code=422, detail="Una actividad no puede depender de sí misma")

    rows = db.execute(
        "SELECT item_id, dependencies_json FROM project_items"
    ).fetchall()
    known_ids = {row["item_id"] for row in rows}
    missing = sorted(set(dependencies) - known_ids)
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Dependencias inexistentes: {', '.join(missing)}",
        )

    graph: dict[str, list[str]] = {}
    for row in rows:
        try:
            graph[row["item_id"]] = json.loads(row["dependencies_json"] or "[]")
        except (TypeError, json.JSONDecodeError):
            graph[row["item_id"]] = []
    graph[item_id] = dependencies

    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node: str) -> None:
        if node in visiting:
            raise HTTPException(
                status_code=422,
                detail="Las dependencias generan un ciclo en el cronograma",
            )
        if node in visited:
            return
        visiting.add(node)
        for dependency in graph.get(node, []):
            visit(dependency)
        visiting.remove(node)
        visited.add(node)

    for node in graph:
        visit(node)


VALID_STATUSES = {"not_started", "planned", "in_progress", "blocked", "implemented", "verified", "accepted", "discarded"}
VALID_MATURITY = {"initial", "basic", "intermediate", "advanced", "strengthened", "integrated", "consolidated"}
VALID_OWNER_TYPES = {"unassigned", "human", "agent", "team"}

def db_path() -> Path:
    return Path(os.getenv("IA_LAB_MEMORY_DB", str(Path(__file__).resolve().parents[1] / "data" / "project_memory.sqlite3")) )

def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    # Serialize schema inspection and additive migrations.
    db.execute("BEGIN IMMEDIATE")
    db.execute("""CREATE TABLE IF NOT EXISTS project_items (
        item_id TEXT PRIMARY KEY, module_id TEXT NOT NULL, section_id TEXT NOT NULL,
        task TEXT NOT NULL, status TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
        next_action TEXT NOT NULL DEFAULT '', evidence_json TEXT NOT NULL DEFAULT '[]',
        decision TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL)""")
    columns = {row["name"] for row in db.execute("PRAGMA table_info(project_items)")}
    migrations = {
        "objective": "TEXT NOT NULL DEFAULT ''",
        "work_description": "TEXT NOT NULL DEFAULT ''",
        "expected_outcome": "TEXT NOT NULL DEFAULT ''",
        "acceptance_criteria_json": "TEXT NOT NULL DEFAULT '[]'",
        "maturity": "TEXT NOT NULL DEFAULT 'initial'",
        "owner_type": "TEXT NOT NULL DEFAULT 'unassigned'",
        "owner_id": "TEXT NOT NULL DEFAULT ''",
        "priority": "INTEGER NOT NULL DEFAULT 3",
        "planned_start": "TEXT NOT NULL DEFAULT ''",
        "planned_finish": "TEXT NOT NULL DEFAULT ''",
        "duration_days": "INTEGER",
        "actual_start": "TEXT NOT NULL DEFAULT ''",
        "actual_finish": "TEXT NOT NULL DEFAULT ''",
        "dependencies_json": "TEXT NOT NULL DEFAULT '[]'",
        "milestone": "INTEGER NOT NULL DEFAULT 0",
    }
    for column, definition in migrations.items():
        if column not in columns:
            db.execute(f"ALTER TABLE project_items ADD COLUMN {column} {definition}")
    db.execute("""CREATE TABLE IF NOT EXISTS project_schedule_baselines (
        baseline_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        note TEXT NOT NULL DEFAULT '',
        snapshot_json TEXT NOT NULL,
        snapshot_sha256 TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )""")
    baseline_columns = {row["name"] for row in db.execute("PRAGMA table_info(project_schedule_baselines)")}
    if "snapshot_sha256" not in baseline_columns:
        db.execute("ALTER TABLE project_schedule_baselines ADD COLUMN snapshot_sha256 TEXT")
    db.execute("""CREATE TABLE IF NOT EXISTS project_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, item_id TEXT NOT NULL,
        event_json TEXT NOT NULL, created_at TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS project_activity_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, event_type TEXT NOT NULL,
        source TEXT NOT NULL, summary TEXT NOT NULL, work_item_id TEXT,
        actor_type TEXT NOT NULL, actor_id TEXT, session_id TEXT,
        runtime_id TEXT, model_id TEXT, process_pid INTEGER, gpu_uuid TEXT,
        confidence REAL NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL)""")
    # Additive migration: legacy event rows remain intact.
    activity_columns = {
        row["name"] for row in db.execute(
            "PRAGMA table_info(project_activity_events)"
        )
    }
    activity_migrations = {
        "event_id": "TEXT",
        "schema_version": "INTEGER NOT NULL DEFAULT 1",
        "producer_id": "TEXT",
        "source_instance_id": "TEXT",
        "idempotency_key": "TEXT",
        "correlation_id": "TEXT",
        "parent_event_id": "TEXT",
        "tool_name": "TEXT",
        "tool_invocation_id": "TEXT",
        "repository": "TEXT",
        "branch": "TEXT",
        "git_head": "TEXT",
        "file_path": "TEXT",
        "change_kind": "TEXT",
        "before_sha256": "TEXT",
        "after_sha256": "TEXT",
        "redaction_status": "TEXT NOT NULL DEFAULT 'not_assessed'",
        "event_fingerprint": "TEXT",
    }
    for column, definition in activity_migrations.items():
        if column not in activity_columns:
            db.execute(
                f"ALTER TABLE project_activity_events "
                f"ADD COLUMN {column} {definition}"
            )

    # Give historical rows stable identifiers without changing their content.
    legacy_rows = db.execute(
        "SELECT id FROM project_activity_events WHERE event_id IS NULL"
    ).fetchall()
    for legacy_row in legacy_rows:
        db.execute(
            "UPDATE project_activity_events SET event_id=? WHERE id=?",
            (str(uuid.uuid4()), legacy_row["id"]),
        )

    db.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS
        idx_activity_event_id_unique
        ON project_activity_events(event_id)
    """)
    db.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS
        idx_activity_producer_idempotency
        ON project_activity_events(producer_id, idempotency_key)
        WHERE producer_id IS NOT NULL
          AND idempotency_key IS NOT NULL
    """)
    db.execute("""
        CREATE INDEX IF NOT EXISTS
        idx_activity_work_item_cursor
        ON project_activity_events(work_item_id, id DESC)
    """)
    for module in MODULES:
        for section in module["sections"]:
            for index, task in enumerate(section["tasks"]):
                item_id = f'{module["id"]}/{section["id"]}/{index}'
                db.execute("""INSERT OR IGNORE INTO project_items
                    (item_id,module_id,section_id,task,status,updated_at)
                    VALUES (?,?,?,?,?,?)""",
                    (item_id,module["id"],section["id"],task,"planned",now()))
    db.commit()
    return db

def now() -> str:
    return datetime.now(timezone.utc).isoformat()

def serialize(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["evidence"] = json.loads(data.pop("evidence_json"))
    data["acceptance_criteria"] = json.loads(data.pop("acceptance_criteria_json", "[]"))
    data["dependencies"] = json.loads(data.pop("dependencies_json", "[]"))
    data["milestone"] = bool(data.get("milestone", 0))
    return data

def calculate_project_schedule(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Calculate calendar-day CPM only when every active item has a usable duration.

    Durations are inclusive calendar days. Explicit duration_days wins; otherwise
    a complete planned date range derives its duration. No work-week assumptions.
    """
    active = [item for item in items if item.get("status") != "discarded"]
    known = {item["item_id"] for item in active}
    missing_duration: list[str] = []
    invalid_dependencies: list[dict[str, str]] = []
    durations: dict[str, int] = {}
    graph: dict[str, list[str]] = {}

    for item in active:
        item_id = item["item_id"]
        dependencies = item.get("dependencies") or []
        unknown = sorted(set(dependencies) - known)
        if unknown:
            invalid_dependencies.append({
                "item_id": item_id,
                "detail": "Dependencias fuera del conjunto activo: " + ", ".join(unknown),
            })
        graph[item_id] = [dep for dep in dependencies if dep in known]

        duration = item.get("duration_days")
        if duration is None and item.get("planned_start") and item.get("planned_finish"):
            try:
                start = date.fromisoformat(item["planned_start"])
                finish = date.fromisoformat(item["planned_finish"])
                duration = (finish - start).days + 1
            except (TypeError, ValueError):
                duration = None
        if duration is None or isinstance(duration, bool) or duration < 0:
            missing_duration.append(item_id)
        else:
            durations[item_id] = int(duration)

    if missing_duration or invalid_dependencies:
        return {
            "complete": False,
            "duration_unit": "calendar_days_inclusive",
            "project_duration_days": None,
            "critical_path": [],
            "critical_items": [],
            "items": [],
            "missing_duration_items": missing_duration,
            "invalid_dependencies": invalid_dependencies,
            "message": "Ruta crítica no calculable: faltan duraciones o hay dependencias inválidas.",
        }

    # Kahn topological sort. A cycle is reported defensively even though writes
    # are validated at the API boundary.
    successors: dict[str, list[str]] = {item_id: [] for item_id in known}
    indegree = {item_id: 0 for item_id in known}
    for item_id, dependencies in graph.items():
        indegree[item_id] = len(dependencies)
        for dependency in dependencies:
            successors[dependency].append(item_id)

    queue = sorted(item_id for item_id, degree in indegree.items() if degree == 0)
    order: list[str] = []
    while queue:
        node = queue.pop(0)
        order.append(node)
        for successor in successors[node]:
            indegree[successor] -= 1
            if indegree[successor] == 0:
                queue.append(successor)
                queue.sort()

    if len(order) != len(known):
        return {
            "complete": False,
            "duration_unit": "calendar_days_inclusive",
            "project_duration_days": None,
            "critical_path": [],
            "critical_items": [],
            "items": [],
            "missing_duration_items": [],
            "invalid_dependencies": [],
            "message": "Ruta crítica no calculable: el grafo contiene un ciclo.",
        }

    early_start: dict[str, int] = {}
    early_finish: dict[str, int] = {}
    for node in order:
        early_start[node] = max((early_finish[dep] for dep in graph[node]), default=0)
        early_finish[node] = early_start[node] + durations[node]

    project_duration = max(early_finish.values(), default=0)
    late_finish: dict[str, int] = {}
    late_start: dict[str, int] = {}
    for node in reversed(order):
        late_finish[node] = min(
            (late_start[successor] for successor in successors[node]),
            default=project_duration,
        )
        late_start[node] = late_finish[node] - durations[node]

    metrics = []
    critical_items = []
    for node in order:
        total_float = late_start[node] - early_start[node]
        metrics.append({
            "item_id": node,
            "duration_days": durations[node],
            "early_start_day": early_start[node],
            "early_finish_day": early_finish[node],
            "late_start_day": late_start[node],
            "late_finish_day": late_finish[node],
            "total_float_days": total_float,
            "critical": total_float == 0,
        })
        if total_float == 0:
            critical_items.append(node)

    # Return one real, connected critical sequence (deterministically chosen).
    # Keep the complete zero-float set separately because parallel critical
    # paths may exist and must not be flattened into a fictitious sequence.
    terminals = sorted(
        node for node in known
        if early_finish[node] == project_duration
        and late_start[node] == early_start[node]
    )
    critical_path: list[str] = []
    if terminals:
        node = terminals[0]
        reverse_path = [node]
        while True:
            predecessors = sorted(
                dependency for dependency in graph[node]
                if early_finish[dependency] == early_start[node]
                and late_start[dependency] == early_start[dependency]
            )
            if not predecessors:
                break
            node = predecessors[0]
            reverse_path.append(node)
        critical_path = list(reversed(reverse_path))

    return {
        "complete": True,
        "duration_unit": "calendar_days_inclusive",
        "project_duration_days": project_duration,
        "critical_path": critical_path,
        "critical_items": critical_items,
        "items": metrics,
        "missing_duration_items": [],
        "invalid_dependencies": [],
        "message": "Ruta crítica calculada sobre todas las actividades activas.",
    }




def baseline_snapshot_digest(snapshot_json: str) -> str:
    return hashlib.sha256(snapshot_json.encode("utf-8")).hexdigest()


def build_schedule_variance(
    baseline: dict[str, Any],
    current_items: list[dict[str, Any]],
    as_of: date,
) -> dict[str, Any]:
    baseline_items = {item["item_id"]: item for item in baseline["items"]}
    excluded_at_baseline = set(baseline.get("excluded_item_ids") or [])
    current = {item["item_id"]: item for item in current_items}
    rows: list[dict[str, Any]] = []
    counts = {
        "start_delayed": 0, "finish_overdue": 0, "in_progress": 0, "in_progress_overdue": 0, "finished": 0,
        "not_started": 0, "discarded": 0, "new_after_baseline": 0,
        "missing_current_item": 0,
    }

    for item_id, base in baseline_items.items():
        item = current.get(item_id)
        if item is None:
            state = "missing_current_item"
            counts[state] += 1
            actual_start = actual_finish = None
            start_variance = finish_variance = None
        elif item["status"] == "discarded":
            state = "discarded"
            counts[state] += 1
            actual_start = item.get("actual_start") or None
            actual_finish = item.get("actual_finish") or None
            start_variance = finish_variance = None
        else:
            actual_start = item.get("actual_start") or None
            actual_finish = item.get("actual_finish") or None
            start_variance = (
                (date.fromisoformat(actual_start) - date.fromisoformat(base["planned_start"])).days
                if actual_start else None
            )
            finish_variance = (
                (date.fromisoformat(actual_finish) - date.fromisoformat(base["planned_finish"])).days
                if actual_finish else None
            )
            if actual_finish:
                state = "finished"
            elif actual_start and as_of > date.fromisoformat(base["planned_finish"]):
                state = "in_progress_overdue"
            elif actual_start:
                state = "in_progress"
            elif as_of > date.fromisoformat(base["planned_finish"]):
                state = "finish_overdue"
            elif as_of > date.fromisoformat(base["planned_start"]):
                state = "start_delayed"
            else:
                state = "not_started"
            counts[state] += 1

        rows.append({
            "item_id": item_id, "task": (item or base)["task"], "state": state,
            "baseline_start": base["planned_start"], "baseline_finish": base["planned_finish"],
            "actual_start": actual_start, "actual_finish": actual_finish,
            "start_variance_days": start_variance, "finish_variance_days": finish_variance,
            "milestone": base["milestone"],
        })

    for item_id, item in current.items():
        if item_id in baseline_items or item_id in excluded_at_baseline:
            continue
        counts["new_after_baseline"] += 1
        rows.append({
            "item_id": item_id, "task": item["task"], "state": "new_after_baseline",
            "baseline_start": None, "baseline_finish": None,
            "actual_start": item.get("actual_start") or None,
            "actual_finish": item.get("actual_finish") or None,
            "start_variance_days": None, "finish_variance_days": None,
            "milestone": bool(item.get("milestone")),
        })

    return {
        "baseline_id": baseline["baseline_id"],
        "baseline_name": baseline["name"],
        "as_of": as_of.isoformat(),
        "items": rows,
        "counts": counts,
        "message": "Las variaciones se calculan contra fechas aprobadas; no se estima avance ni fecha de término.",
    }


@router.get("/schedule/baselines")
def list_schedule_baselines() -> dict[str, Any]:
    db = connect()
    try:
        rows = db.execute(
            "SELECT baseline_id,name,note,snapshot_sha256,created_at FROM project_schedule_baselines ORDER BY created_at DESC"
        ).fetchall()
        return {"baselines": [dict(row) for row in rows]}
    finally:
        db.close()


@router.post("/schedule/baselines")
def create_schedule_baseline(request: ScheduleBaselineCreate) -> dict[str, Any]:
    db = connect()
    try:
        if not request.name.strip():
            raise HTTPException(status_code=422, detail="El nombre de la línea base no puede estar vacío")
        all_active_items = [serialize(row) for row in db.execute(
            "SELECT * FROM project_items WHERE status != 'discarded' ORDER BY item_id"
        )]
        items = [
            item for item in all_active_items
            if item.get("planned_start") and item.get("planned_finish")
        ]
        excluded_item_ids = [item["item_id"] for item in all_active_items if item not in items]
        if not items:
            raise HTTPException(
                status_code=422,
                detail={"message": "No hay actividades con fechas completas para congelar una línea base."},
            )
        inconsistent_durations = []
        for item in items:
            planned_days = (
                date.fromisoformat(item["planned_finish"])
                - date.fromisoformat(item["planned_start"])
            ).days + 1
            if item.get("duration_days") is not None and item["duration_days"] != planned_days:
                inconsistent_durations.append(item["item_id"])
        if inconsistent_durations:
            raise HTTPException(
                status_code=422,
                detail={"message": "La duración explícita no coincide con las fechas planificadas.", "inconsistent_duration_items": inconsistent_durations},
            )
        schedule = calculate_project_schedule(items)
        if not schedule["complete"]:
            raise HTTPException(
                status_code=422,
                detail={"message": "No se puede congelar la línea base: el cronograma no es calculable.", "schedule": schedule},
            )
        schedule_items = {item["item_id"]: item for item in schedule["items"]}
        snapshot = {
            "version": 1,
            "excluded_item_ids": excluded_item_ids,
            "items": [{
                "item_id": item["item_id"], "task": item["task"],
                "planned_start": item["planned_start"], "planned_finish": item["planned_finish"],
                "duration_days": schedule_items[item["item_id"]]["duration_days"],
                "dependencies": item.get("dependencies") or [],
                "milestone": bool(item.get("milestone")),
                "owner_type": item.get("owner_type"), "owner_id": item.get("owner_id"),
            } for item in items],
            "project_duration_days": schedule["project_duration_days"],
            "critical_path": schedule["critical_path"],
            "critical_items": schedule["critical_items"],
            "duration_unit": schedule["duration_unit"],
        }
        baseline_id = str(uuid.uuid4())
        created_at = now()
        snapshot_json = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        snapshot_sha256 = baseline_snapshot_digest(snapshot_json)
        db.execute(
            "INSERT INTO project_schedule_baselines (baseline_id,name,note,snapshot_json,snapshot_sha256,created_at) VALUES (?,?,?,?,?,?)",
            (baseline_id, request.name.strip(), request.note.strip(), snapshot_json, snapshot_sha256, created_at),
        )
        db.commit()
        return {
            "baseline_id": baseline_id, "name": request.name.strip(),
            "note": request.note.strip(), "created_at": created_at,
            "item_count": len(items), "excluded_item_count": len(excluded_item_ids),
            "project_duration_days": schedule["project_duration_days"],
            "critical_path": schedule["critical_path"], "snapshot_sha256": snapshot_sha256,
            "immutable": True,
        }
    finally:
        db.close()


@router.get("/schedule/baselines/{baseline_id}/variance")
def get_schedule_variance(baseline_id: str) -> dict[str, Any]:
    db = connect()
    try:
        row = db.execute(
            "SELECT baseline_id,name,note,snapshot_json,snapshot_sha256,created_at FROM project_schedule_baselines WHERE baseline_id=?",
            (baseline_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Línea base no encontrada")
        observed_digest = baseline_snapshot_digest(row["snapshot_json"])
        if not row["snapshot_sha256"] or observed_digest != row["snapshot_sha256"]:
            raise HTTPException(status_code=409, detail="La integridad de la línea base no coincide con su SHA-256 almacenado")
        baseline = {
            "baseline_id": row["baseline_id"], "name": row["name"],
            "note": row["note"], "created_at": row["created_at"],
            **json.loads(row["snapshot_json"]),
        }
        current_items = [serialize(item) for item in db.execute("SELECT * FROM project_items ORDER BY item_id")]
        return build_schedule_variance(baseline, current_items, date.today())
    finally:
        db.close()


@router.get("/schedule")
def get_project_schedule() -> dict[str, Any]:
    db = connect()
    try:
        items = [serialize(row) for row in db.execute(
            "SELECT * FROM project_items ORDER BY module_id, section_id, item_id"
        )]
        return calculate_project_schedule(items)
    finally:
        db.close()


@router.get("")
def get_project_memory() -> dict[str, Any]:
    db = connect()
    try:
        rows = [serialize(row) for row in db.execute("SELECT * FROM project_items ORDER BY module_id, section_id, item_id")]
        events = [dict(row) for row in db.execute("SELECT id,item_id,event_json,created_at FROM project_events ORDER BY id DESC LIMIT 100")]
        activity = [dict(row) for row in db.execute("SELECT * FROM project_activity_events ORDER BY id DESC LIMIT 200")]
        for event in activity:
            event["payload"] = json.loads(event.pop("payload_json"))
        return {"version":2,"storage":"sqlite","database":str(db_path()),"modules":MODULES,"items":rows,"events":[{**event,"event":json.loads(event.pop("event_json"))} for event in events],"activity_events":activity}
    finally:
        db.close()

@router.get("/items/{item_id:path}/activity")
def get_work_item_activity(
    item_id: str, limit: int = 50, before_id: int | None = None
) -> dict[str, Any]:
    """Return a stable, read-only page of observed activity linked to one WBS item."""
    if not 1 <= limit <= 200:
        raise HTTPException(
            status_code=422,
            detail="limit debe estar entre 1 y 200",
        )
    if before_id is not None and before_id <= 0:
        raise HTTPException(
            status_code=422,
            detail="before_id debe ser un identificador positivo",
        )

    db = connect()
    try:
        item = db.execute(
            "SELECT item_id, task, status FROM project_items WHERE item_id=?",
            (item_id,),
        ).fetchone()
        if item is None:
            raise HTTPException(status_code=404, detail="Tarea WBS no encontrada")

        if before_id is None:
            rows = db.execute(
                """SELECT * FROM project_activity_events
                   WHERE work_item_id=?
                   ORDER BY id DESC LIMIT ?""",
                (item_id, limit + 1),
            ).fetchall()
        else:
            rows = db.execute(
                """SELECT * FROM project_activity_events
                   WHERE work_item_id=? AND id<?
                   ORDER BY id DESC LIMIT ?""",
                (item_id, before_id, limit + 1),
            ).fetchall()

        has_more = len(rows) > limit
        page = rows[:limit]
        events = []
        for row in page:
            event = dict(row)
            event["payload"] = json.loads(event.pop("payload_json"))
            events.append(event)

        return {
            "work_item": dict(item),
            "events": events,
            "count": len(events),
            "has_more": has_more,
            "next_before_id": events[-1]["id"] if has_more and events else None,
        }
    finally:
        db.close()


@router.put("/items/{item_id:path}")
def update_project_item(item_id: str, update: ItemUpdate) -> dict[str, Any]:
    db = connect()
    try:
        row = db.execute("SELECT * FROM project_items WHERE item_id=?", (item_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Tarea de memoria no encontrada")
        changes = update.model_dump(exclude_unset=True)
        if "status" in changes and changes["status"] not in VALID_STATUSES:
            raise HTTPException(status_code=422, detail="Estado no permitido")
        if "maturity" in changes and changes["maturity"] not in VALID_MATURITY:
            raise HTTPException(status_code=422, detail="Nivel de madurez no permitido")
        if "owner_type" in changes and changes["owner_type"] not in VALID_OWNER_TYPES:
            raise HTTPException(status_code=422, detail="Tipo de responsable no permitido")
        if "priority" in changes and (changes["priority"] is None or not 1 <= changes["priority"] <= 5):
            raise HTTPException(status_code=422, detail="La prioridad debe estar entre 1 y 5")
        if "duration_days" in changes and changes["duration_days"] is not None and changes["duration_days"] < 0:
            raise HTTPException(status_code=422, detail="La duración no puede ser negativa")
        current = serialize(row)
        merged = {**current, **changes}
        validate_schedule_update(db, item_id, merged, set(changes))
        if merged["status"] in {"verified", "accepted"} and not merged["evidence"]:
            raise HTTPException(status_code=422, detail="Las tareas verificadas o aceptadas requieren al menos una referencia de evidencia")
        if merged["status"] == "accepted" and current["status"] not in {"verified", "accepted"}:
            raise HTTPException(status_code=422, detail="Una tarea solo puede aceptarse después de estar verificada")
        timestamp = now()
        db.execute("""UPDATE project_items SET status=?,notes=?,next_action=?,evidence_json=?,decision=?,updated_at=?,
            objective=?,work_description=?,expected_outcome=?,acceptance_criteria_json=?,maturity=?,
            owner_type=?,owner_id=?,priority=?,planned_start=?,planned_finish=?,duration_days=?,
            actual_start=?,actual_finish=?,dependencies_json=?,milestone=? WHERE item_id=?""",
            (merged["status"],merged["notes"],merged["next_action"],
             json.dumps(merged["evidence"],ensure_ascii=False),merged["decision"],timestamp,
             merged["objective"],merged["work_description"],merged["expected_outcome"],
             json.dumps(merged["acceptance_criteria"],ensure_ascii=False),merged["maturity"],
             merged["owner_type"],merged["owner_id"],merged["priority"],merged["planned_start"],
             merged["planned_finish"],merged["duration_days"],merged["actual_start"],
             merged["actual_finish"],json.dumps(merged["dependencies"],ensure_ascii=False),
             int(merged["milestone"]),item_id))
        db.execute("INSERT INTO project_events(item_id,event_json,created_at) VALUES(?,?,?)",
            (item_id,json.dumps({"before":current,"after":{**merged,"updated_at":timestamp}},ensure_ascii=False),timestamp))
        db.commit()
        updated = db.execute("SELECT * FROM project_items WHERE item_id=?", (item_id,)).fetchone()
        return serialize(updated)
    finally:
        db.close()


def persist_activity_event(event: ActivityEventInput) -> dict[str, Any]:
    is_v2 = event.schema_version == 2

    canonical = activity_event_canonical_json(event)
    event_bytes = canonical.encode("utf-8")

    # Los límites de tamaño y ruta pertenecen exclusivamente al contrato V2.
    if is_v2 and len(event_bytes) > MAX_ACTIVITY_EVENT_BYTES:
        raise HTTPException(
            status_code=413,
            detail="El evento supera el límite de 64 KiB",
        )

    if is_v2:
        validate_activity_file_path(event.file_path)

    fingerprint = activity_event_fingerprint(event)

    db = connect()
    try:
        db.execute("BEGIN IMMEDIATE")

        if is_v2:
            if not event.producer_id or not event.idempotency_key:
                raise HTTPException(
                    status_code=422,
                    detail="Los eventos v2 requieren producer_id e idempotency_key",
                )

            if event.parent_event_id:
                parent = db.execute(
                    "SELECT 1 FROM project_activity_events WHERE event_id=?",
                    (event.parent_event_id,),
                ).fetchone()
                if parent is None:
                    raise HTTPException(
                        status_code=422,
                        detail="parent_event_id no referencia un evento existente",
                    )

        if event.work_item_id:
            exists = db.execute(
                "SELECT 1 FROM project_items WHERE item_id=?",
                (event.work_item_id,),
            ).fetchone()
            if exists is None:
                raise HTTPException(
                    status_code=404,
                    detail="La actividad referencia una tarea inexistente",
                )

        if is_v2:
            existing = db.execute(
                """SELECT * FROM project_activity_events
                   WHERE producer_id=? AND idempotency_key=?""",
                (event.producer_id, event.idempotency_key),
            ).fetchone()

            if existing is not None:
                stored = existing["event_fingerprint"]
                if not stored:
                    stored = stored_activity_event_fingerprint(existing)
                    db.execute(
                        "UPDATE project_activity_events "
                        "SET event_fingerprint=? WHERE id=?",
                        (stored, existing["id"]),
                    )

                if stored != fingerprint:
                    raise HTTPException(
                        status_code=409,
                        detail="La clave idempotente ya existe con contenido diferente",
                    )

                db.commit()
                return {
                    "id": existing["id"],
                    "event_id": existing["event_id"],
                    "created_at": existing["created_at"],
                    "recorded": True,
                    "duplicate": True,
                }

        timestamp = now()
        event_id = str(uuid.uuid4())

        cursor = db.execute(
            """INSERT INTO project_activity_events
            (event_id, schema_version, producer_id, source_instance_id,
             idempotency_key, correlation_id, parent_event_id,
             tool_name, tool_invocation_id, repository, branch, git_head,
             file_path, change_kind, before_sha256, after_sha256,
             redaction_status, event_fingerprint, event_type, source,
             summary, work_item_id, actor_type, actor_id, session_id,
             runtime_id, model_id, process_pid, gpu_uuid, confidence,
             payload_json, created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                event_id, event.schema_version, event.producer_id,
                event.source_instance_id, event.idempotency_key,
                event.correlation_id, event.parent_event_id,
                event.tool_name, event.tool_invocation_id,
                event.repository, event.branch, event.git_head,
                event.file_path, event.change_kind,
                event.before_sha256, event.after_sha256,
                event.redaction_status, fingerprint, event.event_type,
                event.source, event.summary, event.work_item_id,
                event.actor_type, event.actor_id, event.session_id,
                event.runtime_id, event.model_id, event.process_pid,
                event.gpu_uuid, event.confidence,
                json.dumps(event.payload, ensure_ascii=False), timestamp,
            ),
        )
        db.commit()
        return {
            "id": cursor.lastrowid,
            "event_id": event_id,
            "created_at": timestamp,
            "recorded": True,
            "duplicate": False,
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

ACTIVITY_INGEST_TOKEN_ENV = "IA_LAB_ACTIVITY_INGEST_TOKEN"


def require_activity_ingest_token(authorization: str | None = Header(default=None)) -> None:
    """Fail closed unless the caller presents the configured service token."""
    expected = os.getenv(ACTIVITY_INGEST_TOKEN_ENV, "")
    if len(expected) < 32:
        raise HTTPException(status_code=503, detail="Activity Ledger service authentication is not configured")
    if not isinstance(authorization, str) or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid service credentials")
    supplied = authorization[7:]
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Invalid service credentials")


@router.post("/activity-events")
def append_activity_event(
    event: ActivityEventInput,
    _: None = Depends(require_activity_ingest_token),
) -> dict[str, Any]:
    """Authenticated HTTP adapter for the reusable activity-event persistence service."""
    return persist_activity_event(event)
