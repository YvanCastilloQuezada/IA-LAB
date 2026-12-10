from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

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

class ActivityEventInput(BaseModel):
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
    db.execute("""CREATE TABLE IF NOT EXISTS project_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, item_id TEXT NOT NULL,
        event_json TEXT NOT NULL, created_at TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS project_activity_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, event_type TEXT NOT NULL,
        source TEXT NOT NULL, summary TEXT NOT NULL, work_item_id TEXT,
        actor_type TEXT NOT NULL, actor_id TEXT, session_id TEXT,
        runtime_id TEXT, model_id TEXT, process_pid INTEGER, gpu_uuid TEXT,
        confidence REAL NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL)""")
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


@router.post("/activity-events")
def append_activity_event(event: ActivityEventInput) -> dict[str, Any]:
    db = connect()
    try:
        if event.work_item_id:
            exists = db.execute("SELECT 1 FROM project_items WHERE item_id=?", (event.work_item_id,)).fetchone()
            if exists is None:
                raise HTTPException(status_code=404, detail="La actividad referencia una tarea inexistente")
        timestamp = now()
        cursor = db.execute("""INSERT INTO project_activity_events
            (event_type,source,summary,work_item_id,actor_type,actor_id,session_id,
             runtime_id,model_id,process_pid,gpu_uuid,confidence,payload_json,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (event.event_type,event.source,event.summary,event.work_item_id,event.actor_type,
             event.actor_id,event.session_id,event.runtime_id,event.model_id,event.process_pid,
             event.gpu_uuid,event.confidence,json.dumps(event.payload,ensure_ascii=False),timestamp))
        db.commit()
        return {"id":cursor.lastrowid,"created_at":timestamp,"recorded":True}
    finally:
        db.close()
