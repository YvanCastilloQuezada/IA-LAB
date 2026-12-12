from __future__ import annotations

import os
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .config import RuntimeConfig, load_runtimes
from .schemas import ChatRequest, ChatResponse, GpuSnapshot
from .system import correlate_runtime_gpu, read_gpu_snapshot, runtime_listener_pids, runtime_process_tree
from .project_memory import router as project_memory_router
from .schedule_direction import router as schedule_direction_router
from .observations import router as observations_router
from .agent_connectors.registry import ConnectorRegistry
from .agent_connectors.sqlite_inbox import SQLiteObservationInbox
from .agent_connectors.ledger_bridge import AgentEventLedgerBridge
from .agent_connectors.sqlite_sink import SQLiteActivityEventSink
from .observation_service import ObservationService
from .local_observer_outbox import SQLiteEventOutbox

app = FastAPI(title="IA-LAB API", version="0.1.0")
app.include_router(project_memory_router)
app.include_router(schedule_direction_router)
app.include_router(observations_router)

# Explicit in-process registration point. No connector is auto-discovered.
connector_registry = ConnectorRegistry()
app.state.connector_registry = connector_registry

# Durable raw-observation ingress is available to explicitly configured adapters.
# No external connector is discovered or registered automatically.
observation_inbox = SQLiteObservationInbox.from_environment()
app.state.observation_inbox = observation_inbox

event_outbox = SQLiteEventOutbox()
app.state.event_outbox = event_outbox
observation_bridge = AgentEventLedgerBridge(
    sink=SQLiteActivityEventSink(outbox=event_outbox)
)
app.state.observation_service = ObservationService(
    registry=connector_registry,
    bridge=observation_bridge,
    outbox=event_outbox,
)

origins = [item.strip() for item in os.getenv(
    "IA_LAB_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
).split(",") if item.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["*"],
)


def runtime_registry() -> list[RuntimeConfig]:
    try:
        return load_runtimes()
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


async def probe_runtime(
    runtime: RuntimeConfig, gpu_snapshot: dict[str, Any] | None = None,
    inspect_gpu_evidence: bool = True,
) -> dict[str, Any]:
    if inspect_gpu_evidence:
        snapshot = gpu_snapshot if gpu_snapshot is not None else {
            "available": False, "reason": "snapshot no suministrado"
        }
        listener_pids, listener_error = runtime_listener_pids(runtime.base_url)
        process_evidence = runtime_process_tree(listener_pids)
        gpu_evidence = correlate_runtime_gpu(
            runtime, snapshot, listener_pids, listener_error,
            process_pids=process_evidence["pids"] if process_evidence["available"] else None,
            process_evidence=process_evidence,
        )
    else:
        # El catálogo de modelos solo necesita salud y modelos disponibles.
        # La asignación GPU permanece declarativa y explícitamente no verificada.
        gpu_evidence = {
            "gpu_uuid": runtime.gpu_uuid,
            "gpu_assignment_status": "unconfigured" if not runtime.gpu_uuid else "declared_unverified",
            "observed_gpu_uuid": None,
            "listener_pid": None,
            "gpu_process_pid": None,
            "runtime_processes": [],
            "gpu_assignment_reason": "Correlación GPU omitida en el catálogo de modelos",
            "gpu_assignment_observed_at": None,
            "gpu_assignment_source": "not_checked",
        }
    if not runtime.enabled:
        return { "id": runtime.id, "label": runtime.label, "base_url": runtime.base_url,
                **gpu_evidence, "enabled": False, "healthy": False,
                "models": [], "error": "Runtime deshabilitado por configuración" }
    timeout = httpx.Timeout(3.0, connect=2.0)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            health = await client.get(f"{runtime.base_url}/health")
            models_response = await client.get(f"{runtime.base_url}/v1/models")
        models = []
        if models_response.is_success:
            payload = models_response.json()
            models = [item.get("id") for item in payload.get("data", []) if isinstance(item, dict) and item.get("id")]
        return {
            "id": runtime.id, "label": runtime.label, "base_url": runtime.base_url,
            **gpu_evidence, "enabled": True,
            "healthy": health.is_success, "health_status": health.status_code,
            "models": models,
            "models_status": models_response.status_code,
        }
    except (httpx.HTTPError, ValueError) as exc:
        return {"id": runtime.id, "label": runtime.label, "base_url": runtime.base_url,
                **gpu_evidence, "enabled": True, "healthy": False,
                "models": [], "error": str(exc)}


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "ia-lab-api", "version": app.version}


@app.get("/api/system/gpus")
async def gpus() -> GpuSnapshot:
    return GpuSnapshot.model_validate(read_gpu_snapshot())


@app.get("/api/runtimes")
async def runtimes() -> dict[str, Any]:
    configured = runtime_registry()
    gpu_snapshot = read_gpu_snapshot()
    results = [await probe_runtime(runtime, gpu_snapshot) for runtime in configured]
    return {"configured": len(configured), "runtimes": results}


@app.get("/api/models")
async def models() -> dict[str, Any]:
    configured = runtime_registry()
    results = [await probe_runtime(runtime, inspect_gpu_evidence=False) for runtime in configured]
    catalog = [
        {"id": model_id, "runtime_id": runtime["id"], "runtime_label": runtime["label"],
         "gpu_uuid": runtime.get("gpu_uuid"),
         "gpu_assignment_status": runtime.get("gpu_assignment_status", "unconfigured")}
        for runtime in results if runtime.get("healthy")
        for model_id in runtime.get("models", [])
    ]
    return {"models": catalog}


@app.post("/api/chat/completions", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    matches = [runtime for runtime in runtime_registry()
               if runtime.id == request.runtime_id and runtime.enabled]
    if not matches:
        raise HTTPException(status_code=404, detail="Runtime no configurado o deshabilitado")
    runtime = matches[0]
    payload = {
        "model": request.model,
        "messages": [message.model_dump() for message in request.messages],
        "temperature": request.temperature,
        "top_p": request.top_p,
        "top_k": request.top_k,
        "min_p": request.min_p,
        "repeat_penalty": request.repeat_penalty,
        "max_tokens": request.max_tokens,
        "stream": False,
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=5.0)) as client:
            response = await client.post(f"{runtime.base_url}/v1/chat/completions", json=payload)
        response.raise_for_status()
        body = response.json()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail={
            "message": "El runtime devolvió un error",
            "upstream_status": exc.response.status_code,
            "upstream_body": exc.response.text[:2000],
        }) from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=f"No se pudo completar la consulta: {exc}") from exc
    return ChatResponse(runtime_id=runtime.id, upstream_status=response.status_code, response=body)
