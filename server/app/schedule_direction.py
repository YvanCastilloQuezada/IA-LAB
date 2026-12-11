from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import date, datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .project_memory import connect, baseline_snapshot_digest

router = APIRouter(prefix="/api/project-memory/schedule", tags=["project-direction"])


class ProposalDecision(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    rationale: str = Field(min_length=3, max_length=2000)


def _ensure_tables(db: sqlite3.Connection) -> None:
    db.execute("""
        CREATE TABLE IF NOT EXISTS schedule_replan_proposals (
            proposal_id TEXT PRIMARY KEY,
            baseline_id TEXT NOT NULL,
            snapshot_json TEXT NOT NULL,
            snapshot_sha256 TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS schedule_replan_decisions (
            decision_id TEXT PRIMARY KEY,
            proposal_id TEXT NOT NULL,
            decision TEXT NOT NULL CHECK(decision IN ('approved','rejected')),
            rationale TEXT NOT NULL DEFAULT '',
            decided_at TEXT NOT NULL,
            FOREIGN KEY(proposal_id) REFERENCES schedule_replan_proposals(proposal_id)
        )
    """)
    db.execute("""
        CREATE INDEX IF NOT EXISTS idx_replan_decisions_proposal
        ON schedule_replan_decisions(proposal_id, decided_at)
    """)


def _load_baseline(db: sqlite3.Connection, baseline_id: str) -> dict[str, Any]:
    row = db.execute(
        "SELECT baseline_id,name,snapshot_json,snapshot_sha256,created_at "
        "FROM project_schedule_baselines WHERE baseline_id=?",
        (baseline_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Línea base no encontrada")
    if not row["snapshot_sha256"] or baseline_snapshot_digest(row["snapshot_json"]) != row["snapshot_sha256"]:
        raise HTTPException(status_code=409, detail="La integridad de la línea base no coincide con su SHA-256 almacenado")
    return {
        "baseline_id": row["baseline_id"],
        "name": row["name"],
        "created_at": row["created_at"],
        **json.loads(row["snapshot_json"]),
    }


def _build_direction_proposal(
    baseline: dict[str, Any], current_items: list[dict[str, Any]], as_of: date
) -> dict[str, Any]:
    base_items = {item["item_id"]: item for item in baseline["items"]}
    current = {item["item_id"]: item for item in current_items}
    successors: dict[str, list[str]] = {item_id: [] for item_id in base_items}
    for item_id, item in base_items.items():
        for dependency in item.get("dependencies") or []:
            if dependency in successors:
                successors[dependency].append(item_id)

    critical = set(baseline.get("critical_items") or [])
    delayed_states: dict[str, str] = {}
    for item_id, base in base_items.items():
        item = current.get(item_id)
        if item is None or item.get("status") == "discarded":
            continue
        actual_start = item.get("actual_start")
        actual_finish = item.get("actual_finish")
        planned_start = date.fromisoformat(base["planned_start"])
        planned_finish = date.fromisoformat(base["planned_finish"])
        if actual_finish:
            continue
        if actual_start and as_of > planned_finish:
            delayed_states[item_id] = "in_progress_overdue"
        elif not actual_start and as_of > planned_finish:
            delayed_states[item_id] = "finish_overdue"
        elif not actual_start and as_of > planned_start:
            delayed_states[item_id] = "start_delayed"

    impacted: set[str] = set(delayed_states)
    frontier = list(delayed_states)
    while frontier:
        node = frontier.pop()
        for successor in successors.get(node, []):
            successor_item = current.get(successor)
            if successor_item and (
                successor_item.get("status") == "discarded"
                or successor_item.get("actual_finish")
            ):
                continue
            if successor not in impacted:
                impacted.add(successor)
                frontier.append(successor)

    items_by_id = {item["item_id"]: item for item in baseline["items"]}
    findings = []
    for item_id in sorted(impacted):
        base = items_by_id[item_id]
        item = current.get(item_id)
        is_trigger = item_id in delayed_states
        if item is None:
            observed_state = "missing_current_item"
            unknowns = ["La actividad de la línea base no existe en el registro actual."]
        elif item.get("status") == "discarded":
            observed_state = "discarded"
            unknowns = ["La actividad fue descartada después de congelar la línea base."]
        else:
            observed_state = delayed_states.get(item_id, "downstream_dependency_impact")
            unknowns = []
            if not item.get("actual_start"):
                unknowns.append("No existe fecha real de inicio registrada.")
            if not item.get("actual_finish"):
                unknowns.append("No existe fecha real de fin registrada.")
            if is_trigger and not item.get("actual_start"):
                unknowns.append("El retraso se constata por fecha planificada vencida sin inicio real; la causa operativa no está registrada.")
        predecessor_ids = base.get("dependencies") or []
        delayed_predecessors = [dep for dep in predecessor_ids if dep in delayed_states]
        findings.append({
            "item_id": item_id,
            "task": base["task"],
            "baseline_start": base["planned_start"],
            "baseline_finish": base["planned_finish"],
            "duration_days": base["duration_days"],
            "state": observed_state,
            "trigger": is_trigger,
            "critical_at_baseline": item_id in critical,
            "milestone": bool(base.get("milestone")),
            "delayed_predecessors": delayed_predecessors,
            "dependencies": predecessor_ids,
            "observable_facts": (
                ["La fecha de inicio planificada ya pasó y no hay inicio real registrado."]
                if observed_state == "start_delayed" else
                ["La fecha de fin planificada ya pasó y no hay fin real registrado."]
                if observed_state in {"finish_overdue", "in_progress_overdue"} else
                ["Depende de una actividad retrasada según la línea base."]
            ),
            "unknowns": unknowns,
        })

    trigger_count = len(delayed_states)
    critical_triggers = sorted(item_id for item_id in delayed_states if item_id in critical)
    return {
        "schema_version": 1,
        "baseline_id": baseline["baseline_id"],
        "baseline_name": baseline["name"],
        "baseline_sha256_verified": True,
        "as_of": as_of.isoformat(),
        "duration_unit": "calendar_days_inclusive",
        "analysis": {
            "delayed_trigger_count": trigger_count,
            "impacted_item_count": len(impacted),
            "critical_delayed_item_ids": critical_triggers,
            "critical_impacted_item_ids": sorted(impacted & critical),
            "critical_path_affected": bool(impacted & critical),
            "critical_path_at_baseline": baseline.get("critical_path", []),
        },
        "impacted_items": findings,
        "recommendations": [
            "Confirmar con el responsable la causa operativa de cada retraso; el registro actual solo acredita fechas y dependencias.",
            "Revisar primero las actividades críticas retrasadas y sus sucesoras antes de negociar nuevas fechas.",
            "Obtener duración restante validada, disponibilidad de recursos y restricciones de calendario antes de calcular fechas alternativas.",
        ] if impacted else ["No se detectan desviaciones temporales vencidas respecto de esta línea base."],
        "rescheduling_scenarios": [{
            "scenario": "replanificación_controlada",
            "status": "requires_additional_inputs",
            "candidate_dates": None,
            "missing_inputs": [
                "Duración restante validada por actividad.",
                "Disponibilidad y asignación de recursos.",
                "Calendario laboral, feriados y restricciones.",
                "Confirmación del responsable sobre la causa y secuencia de recuperación.",
            ],
            "assumptions": [
                "No se aplican fechas nuevas.",
                "No se realiza nivelación de recursos.",
                "No se modifica la línea base ni el cronograma vigente.",
            ],
        }],
        "decision_boundary": "Esta propuesta es un análisis inmutable. Su aprobación registra conformidad con el análisis, pero no aplica fechas ni modifica actividades.",
    }


@router.post("/baselines/{baseline_id}/proposals")
def create_replan_proposal(baseline_id: str) -> dict[str, Any]:
    db = connect()
    try:
        _ensure_tables(db)
        baseline = _load_baseline(db, baseline_id)
        current_items = []
        for row in db.execute("SELECT * FROM project_items ORDER BY item_id"):
            item = dict(row)
            item["dependencies"] = json.loads(item.pop("dependencies_json", "[]"))
            item["evidence"] = json.loads(item.pop("evidence_json", "[]"))
            item["acceptance_criteria"] = json.loads(item.pop("acceptance_criteria_json", "[]"))
            item["milestone"] = bool(item.get("milestone"))
            current_items.append(item)
        snapshot = _build_direction_proposal(baseline, current_items, date.today())
        proposal_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        snapshot.update({"proposal_id": proposal_id, "created_at": created_at})
        snapshot_json = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(snapshot_json.encode("utf-8")).hexdigest()
        db.execute(
            "INSERT INTO schedule_replan_proposals "
            "(proposal_id,baseline_id,snapshot_json,snapshot_sha256,created_at) VALUES (?,?,?,?,?)",
            (proposal_id, baseline_id, snapshot_json, digest, created_at),
        )
        db.commit()
        return {**snapshot, "snapshot_sha256": digest, "decision": "pending"}
    finally:
        db.close()


@router.get("/proposals")
def list_replan_proposals() -> dict[str, Any]:
    db = connect()
    try:
        _ensure_tables(db)
        rows = db.execute(
            "SELECT p.proposal_id,p.baseline_id,p.snapshot_json,p.snapshot_sha256,p.created_at,"
            "(SELECT d.decision FROM schedule_replan_decisions d WHERE d.proposal_id=p.proposal_id "
            "ORDER BY d.decided_at DESC LIMIT 1) AS decision "
            "FROM schedule_replan_proposals p ORDER BY p.created_at DESC"
        ).fetchall()
        proposals = []
        for row in rows:
            if hashlib.sha256(row["snapshot_json"].encode("utf-8")).hexdigest() != row["snapshot_sha256"]:
                raise HTTPException(status_code=409, detail=f"Integridad alterada en propuesta {row['proposal_id']}")
            proposals.append({
                "proposal_id": row["proposal_id"], "baseline_id": row["baseline_id"],
                "created_at": row["created_at"], "snapshot_sha256": row["snapshot_sha256"],
                "decision": row["decision"] or "pending",
                "summary": json.loads(row["snapshot_json"])["analysis"],
            })
        return {"proposals": proposals}
    finally:
        db.close()


@router.get("/proposals/{proposal_id}")
def get_replan_proposal(proposal_id: str) -> dict[str, Any]:
    db = connect()
    try:
        _ensure_tables(db)
        row = db.execute(
            "SELECT * FROM schedule_replan_proposals WHERE proposal_id=?", (proposal_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Propuesta no encontrada")
        if hashlib.sha256(row["snapshot_json"].encode("utf-8")).hexdigest() != row["snapshot_sha256"]:
            raise HTTPException(status_code=409, detail="La integridad de la propuesta no coincide con su SHA-256")
        decision = db.execute(
            "SELECT decision,rationale,decided_at FROM schedule_replan_decisions "
            "WHERE proposal_id=? ORDER BY decided_at DESC LIMIT 1", (proposal_id,)
        ).fetchone()
        return {
            **json.loads(row["snapshot_json"]),
            "snapshot_sha256": row["snapshot_sha256"],
            "decision": dict(decision) if decision else {"decision": "pending"},
        }
    finally:
        db.close()


@router.post("/proposals/{proposal_id}/decision")
def decide_replan_proposal(proposal_id: str, request: ProposalDecision) -> dict[str, Any]:
    db = connect()
    try:
        _ensure_tables(db)
        row = db.execute(
            "SELECT proposal_id,snapshot_json,snapshot_sha256 FROM schedule_replan_proposals WHERE proposal_id=?",
            (proposal_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Propuesta no encontrada")
        if hashlib.sha256(row["snapshot_json"].encode("utf-8")).hexdigest() != row["snapshot_sha256"]:
            raise HTTPException(status_code=409, detail="La integridad de la propuesta no coincide con su SHA-256")
        prior = db.execute(
            "SELECT decision FROM schedule_replan_decisions WHERE proposal_id=? LIMIT 1",
            (proposal_id,),
        ).fetchone()
        if prior:
            raise HTTPException(status_code=409, detail="La propuesta ya tiene una decisión; genere una nueva propuesta para reconsiderarla")
        decision_id = str(uuid.uuid4())
        decided_at = datetime.now(timezone.utc).isoformat()
        db.execute(
            "INSERT INTO schedule_replan_decisions "
            "(decision_id,proposal_id,decision,rationale,decided_at) VALUES (?,?,?,?,?)",
            (decision_id, proposal_id, request.decision, request.rationale.strip(), decided_at),
        )
        db.commit()
        return {
            "proposal_id": proposal_id, "decision_id": decision_id,
            "decision": request.decision, "rationale": request.rationale.strip(),
            "decided_at": decided_at,
            "schedule_applied": False,
            "message": "La decisión queda registrada. El cronograma operativo no ha sido modificado.",
        }
    finally:
        db.close()
