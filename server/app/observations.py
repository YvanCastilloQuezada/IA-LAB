from typing import Any

from fastapi import APIRouter, HTTPException, Request

from .agent_connectors.registry import ConnectorRegistryError
from .local_observer import ObserverError
from .observation_service import ObservationServiceError


router = APIRouter(prefix="/api/observations", tags=["observations"])


def _service(request: Request) -> Any:
    service = getattr(request.app.state, "observation_service", None)
    if service is None:
        raise HTTPException(
            status_code=503,
            detail="Observation service unavailable",
        )
    return service


@router.get("/status")
def observation_status(request: Request):
    try:
        return _service(request).status()
    except ObservationServiceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/inbox/status")
def observation_inbox_status(request: Request):
    inbox = getattr(request.app.state, "observation_inbox", None)
    if inbox is None:
        raise HTTPException(status_code=503, detail="Observation Inbox unavailable")
    try:
        limits = {
            "max_pending_global": inbox.max_pending_global,
            "max_pending_per_connector": inbox.max_pending_per_connector,
            "busy_timeout_ms": inbox._busy_timeout_ms,
        }
        return {
            "available": True,
            "automatic_capture": False,
            "limits": limits,
            "queue": inbox.get_stats(),
            "storage": inbox.get_storage_stats(),
            "capacity": (
                inbox.check_capacity(max_pending=inbox.max_pending_global)
                if inbox.max_pending_global is not None else None
            ),
        }
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Observation Inbox status unavailable ({type(exc).__name__})",
        ) from exc


@router.get("/connectors")
def observation_connectors(request: Request):
    try:
        return {"connectors": _service(request).list_connectors()}
    except ObservationServiceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/connectors/{connector_id}/collect")
def collect_connector(connector_id: str, request: Request):
    try:
        return _service(request).collect_connector(connector_id)
    except ConnectorRegistryError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ObservationServiceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/local-observer/scan")
def scan_local_repository(request: Request):
    try:
        return _service(request).scan_local_repository()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (ObservationServiceError, ObserverError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/local-observer/persist")
def persist_local_repository_scan(request: Request):
    try:
        return _service(request).persist_local_repository_scan()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (ObservationServiceError, ObserverError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
