from __future__ import annotations

import csv
import io
import os
import shutil
import subprocess
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .config import RuntimeConfig, load_runtimes
from .schemas import ChatRequest, ChatResponse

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


def read_gpus() -> dict[str, Any]:
    executable = shutil.which("nvidia-smi")
    if not executable:
        return {"available": False, "reason": "nvidia-smi no está instalado o no está en PATH", "devices": []}
    query = [
        executable,
        "--query-gpu=uuid,name,memory.total,memory.used,memory.free,utilization.gpu,temperature.gpu",
        "--format=csv,noheader,nounits",
    ]
    try:
        result = subprocess.run(query, capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"available": False, "reason": str(exc), "devices": []}
    if result.returncode != 0:
        return {"available": False, "reason": result.stderr.strip() or "nvidia-smi falló", "devices": []}
    devices = []
    for row in csv.reader(io.StringIO(result.stdout)):
        if len(row) != 7:
            continue
        uuid, name, total, used, free, utilization, temperature = [part.strip() for part in row]
        try:
            devices.append({
                "uuid": uuid, "name": name,
                "memory_total_mib": int(total), "memory_used_mib": int(used),
                "memory_free_mib": int(free), "utilization_percent": int(utilization),
                "temperature_c": int(temperature),
            })
        except ValueError:
            continue
    return {"available": True, "devices": devices}


async def probe_runtime(runtime: RuntimeConfig) -> dict[str, Any]:
    if not runtime.enabled:
        return {"id": runtime.id, "label": runtime.label, "base_url": runtime.base_url,
                "gpu_uuid": runtime.gpu_uuid, "enabled": False, "healthy": False,
                "models": [], "error": "Runtime deshabilitado por configuración"}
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
            "gpu_uuid": runtime.gpu_uuid, "enabled": True,
            "healthy": health.is_success, "health_status": health.status_code,
            "models": models,
            "models_status": models_response.status_code,
        }
    except (httpx.HTTPError, ValueError) as exc:
        return {"id": runtime.id, "label": runtime.label, "base_url": runtime.base_url,
                "gpu_uuid": runtime.gpu_uuid, "enabled": True, "healthy": False,
                "models": [], "error": str(exc)}


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "ia-lab-api", "version": app.version}


@app.get("/api/system/gpus")
async def gpus() -> dict[str, Any]:
    return read_gpus()


@app.get("/api/runtimes")
async def runtimes() -> dict[str, Any]:
    configured = runtime_registry()
    results = [await probe_runtime(runtime) for runtime in configured]
    return {"configured": len(configured), "runtimes": results}


@app.get("/api/models")
async def models() -> dict[str, Any]:
    configured = runtime_registry()
    results = [await probe_runtime(runtime) for runtime in configured]
    catalog = [
        {"id": model_id, "runtime_id": runtime["id"], "runtime_label": runtime["label"],
         "gpu_uuid": runtime.get("gpu_uuid")}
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
