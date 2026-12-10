from __future__ import annotations

import os
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .config import RuntimeConfig, load_runtimes
from .schemas import ChatRequest, ChatResponse, GpuSnapshot
from .system import correlate_runtime_gpu, read_gpu_snapshot, runtime_listener_pids, runtime_process_tree, stable_process_pids

app = FastAPI(title="IA-LAB API", version="0.1.0")

origins = [item.strip() for item in os.getenv(
    "IA_LAB_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
).split(",") if item.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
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
    process_observation_before: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if inspect_gpu_evidence:
        snapshot = gpu_snapshot if gpu_snapshot is not None else {
            "available": False, "reason": "snapshot no suministrado"
        }
        before = process_observation_before
        if before is None:
            listener_pids, listener_error = runtime_listener_pids(runtime.base_url)
            before = {
                "listener_pids": listener_pids,
                "listener_error": listener_error,
                "process_evidence": runtime_process_tree(listener_pids),
            }
        listener_pids = before["listener_pids"]
        listener_error = before["listener_error"]
        before_tree = before["process_evidence"]
        after_tree = runtime_process_tree(listener_pids)
        stable_pids = stable_process_pids(before_tree, after_tree)
        process_evidence = {
            **after_tree,
            "identity_check_performed": True,
            "stable_pids": stable_pids,
            "identity_check_complete": bool(
                before_tree.get("inspection_complete")
                and after_tree.get("inspection_complete")
            ),
        }
        gpu_evidence = correlate_runtime_gpu(
            runtime, snapshot, listener_pids, listener_error,
            process_pids=stable_pids,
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
    observations = {}
    for runtime in configured:
        if runtime.enabled:
            listener_pids, listener_error = runtime_listener_pids(runtime.base_url)
            observations[runtime.id] = {
                "listener_pids": listener_pids,
                "listener_error": listener_error,
                "process_evidence": runtime_process_tree(listener_pids),
            }
    gpu_snapshot = read_gpu_snapshot()
    results = [
        await probe_runtime(
            runtime, gpu_snapshot,
            process_observation_before=observations.get(runtime.id),
        )
        for runtime in configured
    ]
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
