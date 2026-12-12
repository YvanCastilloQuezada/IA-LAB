import os
import sqlite3
from datetime import date

from fastapi.testclient import TestClient

from app.main import app
from app.project_memory import build_schedule_variance, calculate_project_schedule
from app.system import read_gpu_snapshot


os.environ.setdefault('IA_LAB_ACTIVITY_INGEST_TOKEN', 't' * 43)
client = TestClient(app, headers={'Authorization': 'Bearer ' + 't' * 43})


def test_health_contract():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["service"] == "ia-lab-api"


def test_gpu_contract_is_explicit_when_unavailable(monkeypatch):
    monkeypatch.setattr("app.system.shutil.which", lambda _: None)
    result = read_gpu_snapshot()
    assert result["available"] is False
    assert result["source"] == "nvidia-smi"
    assert result["captured_at"]
    assert result["devices"] == []


def test_gpu_snapshot_parses_extended_metrics_and_processes(monkeypatch):
    class Completed:
        def __init__(self, stdout):
            self.returncode = 0
            self.stderr = ""
            self.stdout = stdout

    responses = iter([
        Completed(
            "GPU-abc, NVIDIA Test GPU, 12288, 1024, 11264, 20, 45, 595.99, P2, 35, 120.5, 1800, 1800, 7000, 4, 16\n"
            "GPU-def, NVIDIA Second GPU, 4096, 512, 3584, 0, 44, 595.99, P8, 30 %, N/A, 210, 210, 405, 1, 8\n"
        ),
        Completed("GPU-abc, 1234, /usr/bin/llama-server, 900\n"),
    ])
    monkeypatch.setattr("app.system.shutil.which", lambda _: "/usr/bin/nvidia-smi")
    monkeypatch.setattr("app.system.subprocess.run", lambda *args, **kwargs: next(responses))
    result = read_gpu_snapshot()

    assert result["available"] is True
    assert len(result["devices"]) == 2
    first, second = result["devices"]
    assert first["power_draw_w"] == 120.5
    assert first["pcie_link_generation"] == 4
    assert first["pcie_link_width"] == 16
    assert first["processes"][0] == {
        "pid": 1234, "name": "/usr/bin/llama-server", "memory_used_mib": 900,
    }
    assert first["processes_available"] is True
    assert second["power_draw_w"] is None
    assert second["fan_percent"] == 30
    assert second["processes"] == []


def test_gpu_process_failure_does_not_discard_gpu_metrics(monkeypatch):
    class Completed:
        returncode = 0
        stderr = ""
        stdout = "GPU-abc, NVIDIA Test GPU, 12288, 1024, 11264, 20, 45, 595.99, P2, 35, 120.5, 1800, 1800, 7000, 4, 16\n"

    calls = iter([Completed(), type("Failed", (), {
        "returncode": 1, "stderr": "process query unsupported", "stdout": ""
    })()])
    monkeypatch.setattr("app.system.shutil.which", lambda _: "/usr/bin/nvidia-smi")
    monkeypatch.setattr("app.system.subprocess.run", lambda *args, **kwargs: next(calls))
    result = read_gpu_snapshot()
    assert result["available"] is True
    assert result["devices"][0]["processes_available"] is False
    assert result["processes_reason"] == "process query unsupported"


def test_gpu_snapshot_preserves_device_when_optional_metrics_are_unavailable(monkeypatch):
    class Completed:
        returncode = 0
        stderr = ""
        stdout = (
            "GPU-abc, NVIDIA Test GPU, 12288, 1024, 11264, N/A, 45, 595.99, P8, N/A, N/A, 210, 210, 405, 1, 16\n"
        )

    monkeypatch.setattr("app.system.shutil.which", lambda _: "/usr/bin/nvidia-smi")
    monkeypatch.setattr("app.system.subprocess.run", lambda *args, **kwargs: Completed())
    result = read_gpu_snapshot()
    assert result["available"] is True
    assert result["devices"][0]["utilization_percent"] is None
    assert result["devices"][0]["fan_percent"] is None
    assert result["devices"][0]["power_draw_w"] is None


def test_gpu_endpoint_returns_typed_snapshot(monkeypatch):
    monkeypatch.setattr("app.main.read_gpu_snapshot", lambda: {
        "available": True,
        "source": "nvidia-smi",
        "captured_at": "2026-12-10T00:00:00+00:00",
        "devices": [{
            "uuid": "GPU-abc", "name": "NVIDIA Test GPU",
            "memory_total_mib": 12288, "memory_used_mib": 1024,
            "memory_free_mib": 11264, "utilization_percent": 20,
            "temperature_c": 45, "driver_version": "595.99",
            "processes": [{"pid": 42, "name": "llama-server", "memory_used_mib": 900}],
        }],
    })
    response = client.get("/api/system/gpus")
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "nvidia-smi"
    assert body["devices"][0]["uuid"] == "GPU-abc"
    assert body["devices"][0]["processes"][0]["pid"] == 42


def test_runtime_registry_empty_by_default(monkeypatch):
    monkeypatch.setenv("IA_LAB_RUNTIMES_JSON", "[]")
    response = client.get("/api/runtimes")
    assert response.status_code == 200
    assert response.json() == {"configured": 0, "runtimes": []}


def test_chat_rejects_unknown_runtime(monkeypatch):
    monkeypatch.setenv("IA_LAB_RUNTIMES_JSON", "[]")
    response = client.post("/api/chat/completions", json={
        "runtime_id": "missing",
        "model": "default",
        "messages": [{"role": "user", "content": "test"}]
    })
    assert response.status_code == 404



def test_runtime_gpu_correlation_matches_listener_pid_to_gpu_uuid():
    from app.config import RuntimeConfig
    from app.system import correlate_runtime_gpu

    runtime = RuntimeConfig("runtime-a", "Runtime A", "http://127.0.0.1:11800", "GPU-abc")
    snapshot = {"available": True, "devices": [
        {"uuid": "GPU-abc", "processes_available": True, "processes": [{"pid": 1180}]},
        {"uuid": "GPU-def", "processes_available": True, "processes": [{"pid": 1181}]},
    ]}
    result = correlate_runtime_gpu(runtime, snapshot, [1180])
    assert result["gpu_assignment_status"] == "matched"
    assert result["observed_gpu_uuid"] == "GPU-abc"
    assert result["listener_pid"] == 1180


def test_runtime_gpu_correlation_detects_gpu_mismatch():
    from app.config import RuntimeConfig
    from app.system import correlate_runtime_gpu

    runtime = RuntimeConfig("runtime-a", "Runtime A", "http://127.0.0.1:11800", "GPU-abc")
    snapshot = {"available": True, "devices": [
        {"uuid": "GPU-def", "processes_available": True, "processes": [{"pid": 1180}]},
    ]}
    result = correlate_runtime_gpu(runtime, snapshot, [1180])
    assert result["gpu_assignment_status"] == "mismatch"
    assert result["observed_gpu_uuid"] == "GPU-def"


def test_runtime_gpu_correlation_keeps_unknown_when_pid_is_not_observed():
    from app.config import RuntimeConfig
    from app.system import correlate_runtime_gpu

    runtime = RuntimeConfig("runtime-a", "Runtime A", "http://127.0.0.1:11800", "GPU-abc")
    snapshot = {"available": True, "devices": [
        {"uuid": "GPU-abc", "processes_available": True, "processes": []},
    ]}
    result = correlate_runtime_gpu(runtime, snapshot, [1180])
    assert result["gpu_assignment_status"] == "process_not_found"
    assert result["observed_gpu_uuid"] is None


def test_runtime_gpu_correlation_preserves_unavailable_process_telemetry():
    from app.config import RuntimeConfig
    from app.system import correlate_runtime_gpu

    runtime = RuntimeConfig("runtime-a", "Runtime A", "http://127.0.0.1:11800", "GPU-abc")
    result = correlate_runtime_gpu(runtime, {"available": True, "devices": [
        {"uuid": "GPU-abc", "processes_available": False, "processes": []},
    ]}, [1180], None)
    assert result["gpu_assignment_status"] == "process_telemetry_unavailable"
    assert result["observed_gpu_uuid"] is None


def test_runtime_gpu_correlation_reports_listener_not_found():
    from app.config import RuntimeConfig
    from app.system import correlate_runtime_gpu

    runtime = RuntimeConfig("runtime-a", "Runtime A", "http://127.0.0.1:11800", "GPU-abc")
    result = correlate_runtime_gpu(runtime, {"available": True, "devices": []}, [])
    assert result["gpu_assignment_status"] == "listener_not_found"


def test_runtime_listener_distinguishes_socket_without_visible_pid(monkeypatch):
    from app.system import runtime_listener_pids

    class Completed:
        returncode = 0
        stderr = ""
        stdout = "LISTEN 0 4096 127.0.0.1:11800 0.0.0.0:*\\n"

    monkeypatch.setattr("app.system.shutil.which", lambda _: "/usr/bin/ss")
    monkeypatch.setattr("app.system.subprocess.run", lambda *args, **kwargs: Completed())
    pids, error = runtime_listener_pids("http://127.0.0.1:11800")
    assert pids is None
    assert error.startswith("listener_pid_unavailable:")


def test_runtime_listener_rejects_remote_pid_observation():
    from app.system import runtime_listener_pids

    pids, error = runtime_listener_pids("http://192.0.2.10:11800")
    assert pids is None
    assert "remoto" in error


def test_runtime_gpu_correlation_records_snapshot_provenance():
    from app.config import RuntimeConfig
    from app.system import correlate_runtime_gpu

    runtime = RuntimeConfig("runtime-a", "Runtime A", "http://127.0.0.1:11800", "GPU-abc")
    snapshot = {
        "available": True, "source": "nvidia-smi",
        "captured_at": "2026-12-10T12:00:00+00:00",
        "devices": [{"uuid": "GPU-abc", "processes_available": True, "processes": [{"pid": 1180}]}],
    }
    result = correlate_runtime_gpu(runtime, snapshot, [1180])
    assert result["gpu_assignment_status"] == "matched"
    assert result["gpu_assignment_observed_at"] == snapshot["captured_at"]
    assert result["gpu_assignment_source"] == "ss+nvidia-smi PID correlation"


def test_runtime_gpu_correlation_distinguishes_empty_gpu_inventory():
    from app.config import RuntimeConfig
    from app.system import correlate_runtime_gpu

    runtime = RuntimeConfig("runtime-a", "Runtime A", "http://127.0.0.1:11800", "GPU-abc")
    result = correlate_runtime_gpu(runtime, {"available": True, "devices": []}, [1180])
    assert result["gpu_assignment_status"] == "no_gpu_devices"
    assert result["observed_gpu_uuid"] is None


def test_runtime_process_tree_discovers_descendant_pids(tmp_path):
    from app.system import runtime_process_tree

    parent = tmp_path / "100"
    child = tmp_path / "200"
    (parent / "task" / "100").mkdir(parents=True)
    (child / "task" / "200").mkdir(parents=True)
    (parent / "task" / "100" / "children").write_text("200")
    (child / "task" / "200" / "children").write_text("")
    (parent / "cmdline").write_bytes(b"python\x00proxy\x00")
    (child / "cmdline").write_bytes(b"llama-server\x00--port\x0011800\x00")

    result = runtime_process_tree([100], proc_root=tmp_path)
    assert result["available"] is True
    assert result["pids"] == [100, 200]
    assert result["processes"][1]["process_name"] == "llama-server"
    assert "cmdline" not in result["processes"][1]


def test_runtime_gpu_correlation_matches_descendant_compute_pid():
    from app.config import RuntimeConfig
    from app.system import correlate_runtime_gpu

    runtime = RuntimeConfig("runtime-a", "Runtime A", "http://127.0.0.1:11800", "GPU-abc")
    snapshot = {"available": True, "captured_at": "2026-12-10T12:00:00+00:00", "devices": [
        {"uuid": "GPU-abc", "processes_available": True, "processes": [{"pid": 200}]},
    ]}
    evidence = {"available": True, "processes": [{"pid": 100}, {"pid": 200, "cmdline": "llama-server"}]}
    result = correlate_runtime_gpu(
        runtime, snapshot, [100], process_pids=[100, 200], process_evidence=evidence,
    )
    assert result["gpu_assignment_status"] == "matched"
    assert result["listener_pid"] == 100
    assert result["gpu_process_pid"] == 200
    assert len(result["runtime_processes"]) == 2


def test_runtime_process_tree_marks_unobservable_pid_inventory():
    from app.system import runtime_process_tree

    result = runtime_process_tree(None)
    assert result["available"] is False
    assert result["pids"] == []



def test_models_catalog_skips_gpu_process_introspection(monkeypatch):
    from app.config import RuntimeConfig

    runtime = RuntimeConfig("runtime-a", "Runtime A", "http://127.0.0.1:11800", "GPU-abc")
    monkeypatch.setattr("app.main.runtime_registry", lambda: [runtime])

    async def fake_probe(runtime, gpu_snapshot=None, inspect_gpu_evidence=True):
        assert inspect_gpu_evidence is False
        return {
            "id": runtime.id, "label": runtime.label, "healthy": True,
            "models": ["model-a"], "gpu_uuid": runtime.gpu_uuid,
            "gpu_assignment_status": "declared_unverified",
        }

    monkeypatch.setattr("app.main.probe_runtime", fake_probe)
    response = client.get("/api/models")
    assert response.status_code == 200
    assert response.json()["models"] == [{
        "id": "model-a", "runtime_id": "runtime-a", "runtime_label": "Runtime A",
        "gpu_uuid": "GPU-abc", "gpu_assignment_status": "declared_unverified",
    }]



def test_runtime_process_tree_reports_partial_traversal(tmp_path):
    from app.system import runtime_process_tree

    process = tmp_path / "100"
    (process / "task" / "100").mkdir(parents=True)
    # Missing task/children means the descendant inventory is not complete.
    (process / "cmdline").write_bytes(b"python\\x00")
    result = runtime_process_tree([100], proc_root=tmp_path)
    assert result["available"] is True
    assert result["inspection_complete"] is False
    assert result["pids"] == [100]


def test_runtime_process_tree_does_not_claim_unreadable_pid_as_observed(tmp_path):
    from app.system import runtime_process_tree

    result = runtime_process_tree([999], proc_root=tmp_path)
    assert result["available"] is False
    assert result["inspection_complete"] is False
    assert result["pids"] == []
    assert result["unreadable_pids"] == [999]


def test_gpu_correlation_keeps_unknown_when_listener_process_is_unreadable():
    from app.config import RuntimeConfig
    from app.system import correlate_runtime_gpu

    runtime = RuntimeConfig("runtime-a", "Runtime A", "http://127.0.0.1:11800", "GPU-abc")
    snapshot = {"available": True, "devices": [
        {"uuid": "GPU-abc", "processes_available": True, "processes": []},
    ]}
    evidence = {
        "available": False, "inspection_complete": False,
        "processes": [], "pids": [], "unreadable_pids": [1180],
    }
    result = correlate_runtime_gpu(
        runtime, snapshot, [1180], process_pids=[], process_evidence=evidence,
    )
    assert result["gpu_assignment_status"] == "process_tree_incomplete"
    assert result["observed_gpu_uuid"] is None


def test_gpu_correlation_does_not_claim_process_absence_from_partial_tree():
    from app.config import RuntimeConfig
    from app.system import correlate_runtime_gpu

    runtime = RuntimeConfig("runtime-a", "Runtime A", "http://127.0.0.1:11800", "GPU-abc")
    snapshot = {"available": True, "devices": [
        {"uuid": "GPU-abc", "processes_available": True, "processes": []},
    ]}
    evidence = {
        "available": True, "inspection_complete": False,
        "processes": [{"pid": 1180}], "pids": [1180],
    }
    result = correlate_runtime_gpu(
        runtime, snapshot, [1180], process_pids=[1180], process_evidence=evidence,
    )
    assert result["gpu_assignment_status"] == "process_tree_incomplete"
    assert result["observed_gpu_uuid"] is None



def test_runtime_process_tree_records_observed_parent_edges(tmp_path):
    from app.system import runtime_process_tree

    root = tmp_path / "100"
    child = tmp_path / "200"
    grandchild = tmp_path / "300"
    for process in (root, child, grandchild):
        (process / "task" / str(process.name)).mkdir(parents=True)
        (process / "cmdline").write_bytes(b"worker\\x00")
    (root / "task" / "100" / "children").write_text("200")
    (child / "task" / "200" / "children").write_text("300")
    (grandchild / "task" / "300" / "children").write_text("")

    result = runtime_process_tree([100], proc_root=tmp_path)
    by_pid = {item["pid"]: item for item in result["processes"]}
    assert by_pid[100]["parent_pid"] is None
    assert by_pid[100]["descendant_observed"] is False
    assert by_pid[200]["parent_pid"] == 100
    assert by_pid[200]["descendant_observed"] is True
    assert by_pid[300]["parent_pid"] == 200
    assert by_pid[300]["descendant_observed"] is True


def test_runtime_process_tree_does_not_invent_parent_for_multiple_listeners(tmp_path):
    from app.system import runtime_process_tree

    for pid in (100, 200):
        process = tmp_path / str(pid)
        (process / "task" / str(pid)).mkdir(parents=True)
        (process / "task" / str(pid) / "children").write_text("")
        (process / "cmdline").write_bytes(b"listener\\x00")

    result = runtime_process_tree([100, 200], proc_root=tmp_path)
    by_pid = {item["pid"]: item for item in result["processes"]}
    assert by_pid[100]["parent_pid"] is None
    assert by_pid[200]["parent_pid"] is None
    assert by_pid[100]["descendant_observed"] is False
    assert by_pid[200]["descendant_observed"] is False


def test_project_memory_bootstraps_canonical_tree_and_persists_updates(monkeypatch, tmp_path):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "project-memory.sqlite3"))
    response = client.get("/api/project-memory")
    assert response.status_code == 200
    body = response.json()
    assert len(body["modules"]) == 9
    assert any(module["id"] == "project-memory" for module in body["modules"]) is False
    assert any(module["id"] == "gpu-runtime" for module in body["modules"])
    item = next(item for item in body["items"] if item["item_id"] == "gpu-runtime/gpu-monitor/0")
    assert item["status"] == "planned"

    updated = client.put(f"/api/project-memory/items/{item['item_id']}", json={
        "status": "in_progress",
        "notes": "Se está implementando telemetría.",
        "next_action": "Ejecutar pruebas de regresión.",
        "evidence": ["commit:abc123"],
        "decision": "No sumar VRAM entre dispositivos.",
    })
    assert updated.status_code == 200
    assert updated.json()["status"] == "in_progress"
    assert updated.json()["evidence"] == ["commit:abc123"]

    persisted = client.get("/api/project-memory").json()
    stored = next(record for record in persisted["items"] if record["item_id"] == item["item_id"])
    assert stored["status"] == "in_progress"
    assert any(event["item_id"] == item["item_id"] for event in persisted["events"])


def test_project_memory_rejects_unknown_status(monkeypatch, tmp_path):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "project-memory.sqlite3"))
    response = client.put("/api/project-memory/items/gpu-runtime/gpu-monitor/0", json={"status":"done"})
    assert response.status_code == 422


def test_project_memory_rejects_unknown_item(monkeypatch, tmp_path):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "project-memory.sqlite3"))
    response = client.put("/api/project-memory/items/missing/item/0", json={"status":"planned"})
    assert response.status_code == 404


def test_project_memory_requires_evidence_for_verified_and_accepted(monkeypatch, tmp_path):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "project-memory.sqlite3"))
    item_id = "gpu-runtime/gpu-monitor/0"
    verified_without_evidence = client.put(f"/api/project-memory/items/{item_id}", json={"status":"verified"})
    assert verified_without_evidence.status_code == 422

    accepted_before_verification = client.put(f"/api/project-memory/items/{item_id}", json={
        "status":"accepted", "evidence":["commit:abc123"]
    })
    assert accepted_before_verification.status_code == 422

    verified = client.put(f"/api/project-memory/items/{item_id}", json={
        "status":"verified", "evidence":["commit:abc123"]
    })
    assert verified.status_code == 200
    accepted = client.put(f"/api/project-memory/items/{item_id}", json={"status":"accepted"})
    assert accepted.status_code == 200



def test_project_director_wbs_fields_persist(monkeypatch, tmp_path):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "project-director.sqlite3"))
    response = client.get("/api/project-memory")
    assert response.status_code == 200
    item_id = response.json()["items"][0]["item_id"]
    update = client.put(f"/api/project-memory/items/{item_id}", json={
        "objective": "Supervisar y controlar el módulo.",
        "work_description": "Definir alcance, responsable y planificación.",
        "expected_outcome": "Actividad planificada y trazable.",
        "acceptance_criteria": ["Objetivo definido", "Responsable asignado"],
        "maturity": "basic", "owner_type": "agent", "owner_id": "director-agent",
        "priority": 2, "planned_start": "2026-12-11", "planned_finish": "2026-12-15",
        "duration_days": 5, "dependencies": [], "milestone": False,
    })
    assert update.status_code == 200
    body = update.json()
    assert body["objective"] == "Supervisar y controlar el módulo."
    assert body["acceptance_criteria"] == ["Objetivo definido", "Responsable asignado"]
    assert body["maturity"] == "basic"
    assert body["owner_type"] == "agent"
    assert body["priority"] == 2
    assert body["dependencies"] == []
    assert client.get("/api/project-memory").json()["items"][0]["owner_id"] == "director-agent"


def test_project_director_rejects_invalid_planning_values(monkeypatch, tmp_path):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "project-director-invalid.sqlite3"))
    item_id = client.get("/api/project-memory").json()["items"][0]["item_id"]
    assert client.put(f"/api/project-memory/items/{item_id}", json={"maturity":"expert"}).status_code == 422
    assert client.put(f"/api/project-memory/items/{item_id}", json={"owner_type":"robot"}).status_code == 422
    assert client.put(f"/api/project-memory/items/{item_id}", json={"priority":9}).status_code == 422
    assert client.put(f"/api/project-memory/items/{item_id}", json={"duration_days":-1}).status_code == 422


def test_project_director_activity_event_append_only(monkeypatch, tmp_path):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "project-director-events.sqlite3"))
    item_id = client.get("/api/project-memory").json()["items"][0]["item_id"]
    event = {
        "event_type": "file_changed", "source": "instrumented_agent",
        "summary": "Changed a project file before commit.",
        "work_item_id": item_id, "actor_type": "agent", "actor_id": "agent-a",
        "session_id": "session-1", "runtime_id": "runtime-a", "model_id": "model-a",
        "process_pid": 1234, "gpu_uuid": "GPU-test", "confidence": 0.95,
        "payload": {"path":"src/example.py","change":"modified"},
    }
    created = client.post("/api/project-memory/activity-events", json=event, headers={"Authorization": "Bearer " + "t" * 43})
    assert created.status_code == 200
    assert created.json()["recorded"] is True
    assert isinstance(created.json()["id"], int)
    assert created.json()["id"] > 0
    snapshot = client.get("/api/project-memory").json()
    assert len(snapshot["activity_events"]) == 1
    assert snapshot["activity_events"][0]["actor_id"] == "agent-a"
    assert snapshot["activity_events"][0]["gpu_uuid"] == "GPU-test"
    assert snapshot["activity_events"][0]["payload"]["path"] == "src/example.py"


def test_project_director_activity_event_rejects_unknown_work_item(monkeypatch, tmp_path):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "project-director-event-invalid.sqlite3"))
    response = client.post("/api/project-memory/activity-events", json={
        "event_type":"tool_call","source":"agent","summary":"Unknown work item",
        "work_item_id":"missing/item/0",
    })
    assert response.status_code == 404



def test_project_director_cors_allows_put_from_configured_frontend():
    response = client.options("/api/project-memory/items/example", headers={
        "Origin": "http://localhost:5173",
        "Access-Control-Request-Method": "PUT",
        "Access-Control-Request-Headers": "content-type",
    })
    assert response.status_code == 200
    assert "PUT" in response.headers.get("access-control-allow-methods", "")


def test_project_director_v2_event_is_idempotent(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB", str(tmp_path / "project-director-v2-idempotency.sqlite3")
    )
    event = {
        "schema_version": 2,
        "event_type": "file_changed",
        "source": "local_observer",
        "summary": "Observed a local file change.",
        "producer_id": "observer-host-01",
        "source_instance_id": "instance-01",
        "idempotency_key": "change-001",
        "correlation_id": "session-001",
        "repository": "IA-LAB",
        "branch": "work/pr8-validation",
        "git_head": "a" * 40,
        "file_path": "server/app/example.py",
        "change_kind": "modified",
        "before_sha256": "b" * 64,
        "after_sha256": "c" * 64,
        "redaction_status": "not_assessed",
    }

    first = client.post("/api/project-memory/activity-events", json=event)
    second = client.post("/api/project-memory/activity-events", json=event)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["duplicate"] is False
    assert second.json()["duplicate"] is True
    assert first.json()["event_id"] == second.json()["event_id"]
    assert isinstance(first.json()["id"], int)
    assert first.json()["id"] > 0
    assert second.json()["id"] == first.json()["id"]

    snapshot = client.get("/api/project-memory").json()
    assert len(snapshot["activity_events"]) == 1


def test_project_director_v2_requires_producer_and_idempotency(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB", str(tmp_path / "project-director-v2-required.sqlite3")
    )
    response = client.post("/api/project-memory/activity-events", json={
        "schema_version": 2,
        "event_type": "tool_call",
        "source": "agent_connector",
        "summary": "Tool invocation",
        "producer_id": "agent-connector-01",
    })
    assert response.status_code == 422


def test_project_director_v2_rejects_invalid_file_path(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB", str(tmp_path / "project-director-v2-path.sqlite3")
    )
    response = client.post("/api/project-memory/activity-events", json={
        "schema_version": 2,
        "event_type": "file_changed",
        "source": "local_observer",
        "summary": "Invalid path",
        "producer_id": "observer-01",
        "idempotency_key": "path-001",
        "file_path": "../outside-secret.txt",
    })
    assert response.status_code == 422


def test_project_director_v2_rejects_unknown_parent_event(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB", str(tmp_path / "project-director-v2-parent.sqlite3")
    )
    response = client.post("/api/project-memory/activity-events", json={
        "schema_version": 2,
        "event_type": "tool_result",
        "source": "agent_connector",
        "summary": "Child event",
        "producer_id": "agent-connector-01",
        "idempotency_key": "child-001",
        "parent_event_id": "00000000-0000-0000-0000-000000000000",
    })
    assert response.status_code == 422


def test_project_director_v2_rejects_idempotency_payload_conflict(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB", str(tmp_path / "idempotency-conflict.sqlite3")
    )
    base = {
        "schema_version": 2,
        "event_type": "file_changed",
        "source": "local_observer",
        "summary": "Original event",
        "producer_id": "observer-01",
        "idempotency_key": "same-key",
        "file_path": "src/example.py",
    }
    first = client.post("/api/project-memory/activity-events", json=base)
    changed = {**base, "summary": "Different event"}
    second = client.post("/api/project-memory/activity-events", json=changed)

    assert first.status_code == 200
    assert second.status_code == 409
    assert len(client.get("/api/project-memory").json()["activity_events"]) == 1


def test_project_director_v2_rejects_unsafe_paths(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB", str(tmp_path / "unsafe-paths.sqlite3")
    )
    paths = [
        "../secret.txt",
        r"..\secret.txt",
        "C:/secret.txt",
        r"C:\secret.txt",
        r"\\server\share\secret.txt",
        "/etc/passwd",
        "folder/\x00name.txt",
    ]
    for index, path in enumerate(paths):
        response = client.post("/api/project-memory/activity-events", json={
            "schema_version": 2,
            "event_type": "file_changed",
            "source": "local_observer",
            "summary": "Path validation",
            "producer_id": "observer-path-test",
            "idempotency_key": f"path-{index}",
            "file_path": path,
        })
        assert response.status_code == 422, (path, response.text)


def test_project_director_v2_rejects_oversized_event(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB", str(tmp_path / "oversized-event.sqlite3")
    )
    response = client.post("/api/project-memory/activity-events", json={
        "schema_version": 2,
        "event_type": "file_changed",
        "source": "local_observer",
        "summary": "Large payload",
        "producer_id": "observer-large",
        "idempotency_key": "large-001",
        "payload": {"data": "x" * (70 * 1024)},
    })
    assert response.status_code == 413

def test_project_director_v2_migrates_legacy_activity_events(monkeypatch, tmp_path):
    import sqlite3
    import uuid
    from app import project_memory

    database = tmp_path / "legacy-activity.sqlite3"
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(database))

    # Esquema histórico anterior a las columnas v2.
    db = sqlite3.connect(database)
    db.execute("""
        CREATE TABLE project_activity_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            source TEXT NOT NULL,
            summary TEXT NOT NULL,
            work_item_id TEXT,
            actor_type TEXT NOT NULL,
            actor_id TEXT,
            session_id TEXT,
            runtime_id TEXT,
            model_id TEXT,
            process_pid INTEGER,
            gpu_uuid TEXT,
            confidence REAL NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    db.execute("""
        INSERT INTO project_activity_events (
            event_type, source, summary, work_item_id,
            actor_type, actor_id, session_id, runtime_id,
            model_id, process_pid, gpu_uuid, confidence,
            payload_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        "file_changed", "legacy_observer", "Historical event",
        None, "system", "legacy-01", "session-old", None,
        None, None, None, 0.95, '{"preserved":true}',
        "2025-01-15T10:00:00+00:00",
    ))
    db.commit()
    db.close()

    migrated = project_memory.connect()
    try:
        row = migrated.execute(
            "SELECT * FROM project_activity_events WHERE id=1"
        ).fetchone()

        assert row is not None
        assert row["event_type"] == "file_changed"
        assert row["source"] == "legacy_observer"
        assert row["summary"] == "Historical event"
        assert row["actor_id"] == "legacy-01"
        assert row["confidence"] == 0.95
        assert row["payload_json"] == '{"preserved":true}'
        assert row["created_at"] == "2025-01-15T10:00:00+00:00"

        assert row["schema_version"] == 1
        assert row["event_id"]
        uuid.UUID(row["event_id"])
        assert row["event_fingerprint"] is None

        first_event_id = row["event_id"]
        columns = {
            item["name"]
            for item in migrated.execute(
                "PRAGMA table_info(project_activity_events)"
            )
        }
        assert "event_fingerprint" in columns
        assert "idempotency_key" in columns
    finally:
        migrated.close()

    # Una segunda conexión no debe regenerar el identificador histórico.
    migrated_again = project_memory.connect()
    try:
        row_again = migrated_again.execute(
            "SELECT event_id FROM project_activity_events WHERE id=1"
        ).fetchone()
        assert row_again["event_id"] == first_event_id
        assert migrated_again.execute(
            "SELECT COUNT(*) FROM project_activity_events"
        ).fetchone()[0] == 1
    finally:
        migrated_again.close()


def test_project_director_v2_concurrent_idempotency(monkeypatch, tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from app import project_memory

    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB",
        str(tmp_path / "concurrent-idempotency.sqlite3"),
    )

    # Inicializa el esquema antes de iniciar los dos escritores.
    initialized = project_memory.connect()
    initialized.close()

    event = project_memory.ActivityEventInput.model_validate({
        "schema_version": 2,
        "event_type": "file_changed",
        "source": "local_observer",
        "summary": "Concurrent event",
        "producer_id": "concurrent-observer",
        "idempotency_key": "concurrent-key-001",
        "file_path": "src/concurrent.py",
    })

    barrier = Barrier(2)

    def submit():
        barrier.wait(timeout=10)
        return project_memory.append_activity_event(event)

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(submit) for _ in range(2)]
        results = [future.result(timeout=20) for future in futures]

    assert sorted(result["duplicate"] for result in results) == [
        False, True
    ]
    assert results[0]["event_id"] == results[1]["event_id"]

    db = project_memory.connect()
    try:
        rows = db.execute(
            """SELECT COUNT(*) AS total
               FROM project_activity_events
               WHERE producer_id=? AND idempotency_key=?""",
            ("concurrent-observer", "concurrent-key-001"),
        ).fetchone()
        assert rows["total"] == 1
    finally:
        db.close()

def test_project_director_v1_preserves_legacy_contract(monkeypatch, tmp_path):
    import json
    from app import project_memory

    database = tmp_path / "v1-legacy-contract.sqlite3"
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(database))

    response = client.post("/api/project-memory/activity-events", json={
        "event_type": "",
        "source": "",
        "summary": "",
        "process_pid": 0,
        "producer_id": "must-be-ignored",
        "source_instance_id": "must-be-ignored",
        "idempotency_key": "must-be-ignored",
        "parent_event_id": "00000000-0000-0000-0000-000000000000",
        "file_path": "../outside.txt",
        "before_sha256": "invalid",
        "after_sha256": "invalid",
        "redaction_status": "x" * 100,
    })

    assert response.status_code == 200, response.text
    assert response.json()["recorded"] is True
    assert response.json()["duplicate"] is False

    db = project_memory.connect()
    try:
        row = db.execute(
            "SELECT * FROM project_activity_events WHERE id=?",
            (response.json()["id"],),
        ).fetchone()

        assert row is not None
        assert row["schema_version"] == 1
        assert row["event_type"] == ""
        assert row["source"] == ""
        assert row["summary"] == ""
        assert row["process_pid"] == 0
        assert row["producer_id"] is None
        assert row["source_instance_id"] is None
        assert row["idempotency_key"] is None
        assert row["parent_event_id"] is None
        assert row["file_path"] is None
        assert row["before_sha256"] is None
        assert row["after_sha256"] is None
        assert row["redaction_status"] == "not_assessed"
        assert json.loads(row["payload_json"]) == {}
    finally:
        db.close()

def test_project_director_v1_accepts_payload_over_64kib(monkeypatch, tmp_path):
    import json
    from app import project_memory

    database = tmp_path / "v1-large-payload.sqlite3"
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(database))

    content = "x" * (70 * 1024)
    response = client.post("/api/project-memory/activity-events", json={
        "event_type": "legacy_large_payload",
        "source": "legacy_client",
        "summary": "V1 payload compatibility",
        "payload": {"data": content},
    })

    assert response.status_code == 200, response.text

    db = project_memory.connect()
    try:
        row = db.execute(
            "SELECT payload_json FROM project_activity_events WHERE id=?",
            (response.json()["id"],),
        ).fetchone()
        assert row is not None
        stored = json.loads(row["payload_json"])
        assert stored["data"] == content
        assert len(stored["data"]) == 70 * 1024
    finally:
        db.close()

def test_project_director_v2_rejects_invalid_common_fields(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB",
        str(tmp_path / "v2-invalid-common-fields.sqlite3"),
    )

    response = client.post("/api/project-memory/activity-events", json={
        "schema_version": 2,
        "event_type": "",
        "source": "local_observer",
        "summary": "Invalid V2 event",
        "producer_id": "observer-01",
        "idempotency_key": "invalid-common-001",
    })

    assert response.status_code == 422

def test_project_director_v2_rejects_blank_identity_values(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB", str(tmp_path / "blank-identities.sqlite3")
    )

    base = {
        "schema_version": 2,
        "event_type": "file_changed",
        "source": "local_observer",
        "summary": "Identity validation",
        "producer_id": "observer-01",
        "idempotency_key": "identity-001",
    }

    invalid_cases = [
        {"producer_id": ""},
        {"producer_id": "   "},
        {"producer_id": " observer-01"},
        {"idempotency_key": ""},
        {"idempotency_key": "   "},
        {"idempotency_key": "identity-001 "},
    ]

    for index, override in enumerate(invalid_cases):
        payload = {**base, **override}

        # Solo generar una clave única cuando el caso no está
        # probando precisamente el valor de idempotency_key.
        if "idempotency_key" not in override:
            payload["idempotency_key"] = f"identity-{index}"

        response = client.post(
            "/api/project-memory/activity-events",
            json=payload,
        )
        assert response.status_code == 422, (override, response.text)

def test_project_director_v2_validates_git_head_format(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB", str(tmp_path / "git-head-validation.sqlite3")
    )

    base = {
        "schema_version": 2,
        "event_type": "repository_observed",
        "source": "local_observer",
        "summary": "Git head validation",
        "producer_id": "observer-git",
    }

    invalid_values = [
        "not-a-hash",
        "a" * 39,
        "a" * 41,
        "g" * 40,
        "a" * 63,
        "a" * 65,
    ]

    for index, value in enumerate(invalid_values):
        response = client.post(
            "/api/project-memory/activity-events",
            json={
                **base,
                "idempotency_key": f"invalid-git-head-{index}",
                "git_head": value,
            },
        )
        assert response.status_code == 422, (value, response.text)

    for index, value in enumerate(("a" * 40, "b" * 64)):
        response = client.post(
            "/api/project-memory/activity-events",
            json={
                **base,
                "idempotency_key": f"valid-git-head-{index}",
                "git_head": value,
            },
        )
        assert response.status_code == 200, (value, response.text)

def test_project_director_v2_allows_documented_redaction_default(
    monkeypatch, tmp_path
):
    from app import project_memory

    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB", str(tmp_path / "redaction-default.sqlite3")
    )

    event = project_memory.ActivityEventInput.model_validate({
        "schema_version": 2,
        "event_type": "file_changed",
        "source": "local_observer",
        "summary": "Redaction default",
        "producer_id": "observer-redaction",
        "idempotency_key": "redaction-default-001",
    })

    assert event.redaction_status == "not_assessed"

def test_project_director_v2_recovers_missing_stored_fingerprint(
    monkeypatch, tmp_path
):
    from app import project_memory

    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB", str(tmp_path / "fingerprint-recovery.sqlite3")
    )

    event = {
        "schema_version": 2,
        "event_type": "file_changed",
        "source": "local_observer",
        "summary": "Historical fingerprint recovery",
        "producer_id": "fingerprint-observer",
        "idempotency_key": "fingerprint-recovery-001",
        "file_path": "src/recovery.py",
        "payload": {"revision": 1},
    }

    first = client.post(
        "/api/project-memory/activity-events", json=event
    )
    assert first.status_code == 200, first.text
    assert first.json()["duplicate"] is False

    db = project_memory.connect()
    try:
        db.execute(
            """UPDATE project_activity_events
               SET event_fingerprint=NULL WHERE event_id=?""",
            (first.json()["event_id"],),
        )
        db.commit()
    finally:
        db.close()

    replay = client.post(
        "/api/project-memory/activity-events", json=event
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["duplicate"] is True
    assert replay.json()["event_id"] == first.json()["event_id"]

    db = project_memory.connect()
    try:
        row = db.execute(
            """SELECT event_fingerprint
               FROM project_activity_events WHERE event_id=?""",
            (first.json()["event_id"],),
        ).fetchone()
        assert row is not None
        assert row["event_fingerprint"]
        assert len(row["event_fingerprint"]) == 64
    finally:
        db.close()

def test_project_director_v2_migrates_multiple_legacy_rows(
    monkeypatch, tmp_path
):
    import sqlite3
    import uuid
    from app import project_memory

    database = tmp_path / "legacy-batch.sqlite3"
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(database))

    db = sqlite3.connect(database)
    db.execute("""
        CREATE TABLE project_activity_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            source TEXT NOT NULL,
            summary TEXT NOT NULL,
            work_item_id TEXT,
            actor_type TEXT NOT NULL,
            actor_id TEXT,
            session_id TEXT,
            runtime_id TEXT,
            model_id TEXT,
            process_pid INTEGER,
            gpu_uuid TEXT,
            confidence REAL NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    historical = [
        ("event_a", "source_a", "summary_a", '{"n":1}', "2025-01-01T00:00:00+00:00"),
        ("event_b", "source_b", "summary_b", '{"n":2}', "2025-01-02T00:00:00+00:00"),
        ("event_c", "source_c", "summary_c", '{"n":3}', "2025-01-03T00:00:00+00:00"),
    ]

    for event_type, source, summary, payload, created_at in historical:
        db.execute("""
            INSERT INTO project_activity_events (
                event_type, source, summary, actor_type,
                confidence, payload_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            event_type, source, summary, "system",
            1.0, payload, created_at,
        ))

    db.commit()
    db.close()

    migrated = project_memory.connect()
    try:
        rows = migrated.execute("""
            SELECT * FROM project_activity_events ORDER BY id
        """).fetchall()

        assert len(rows) == 3
        event_ids = [row["event_id"] for row in rows]

        assert all(event_ids)
        assert len(set(event_ids)) == 3
        for event_id in event_ids:
            uuid.UUID(event_id)

        for index, row in enumerate(rows):
            expected = historical[index]
            assert row["event_type"] == expected[0]
            assert row["source"] == expected[1]
            assert row["summary"] == expected[2]
            assert row["payload_json"] == expected[3]
            assert row["created_at"] == expected[4]
            assert row["schema_version"] == 1
            assert row["event_fingerprint"] is None
    finally:
        migrated.close()

    migrated_again = project_memory.connect()
    try:
        rows_again = migrated_again.execute("""
            SELECT id, event_id FROM project_activity_events ORDER BY id
        """).fetchall()

        assert len(rows_again) == 3
        assert [row["event_id"] for row in rows_again] == event_ids
    finally:
        migrated_again.close()

def test_project_director_v2_conflict_rolls_back_without_extra_rows(
    monkeypatch, tmp_path
):
    from app import project_memory

    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB", str(tmp_path / "conflict-rollback.sqlite3")
    )

    original = {
        "schema_version": 2,
        "event_type": "file_changed",
        "source": "local_observer",
        "summary": "Original event",
        "producer_id": "rollback-observer",
        "idempotency_key": "rollback-key-001",
        "file_path": "src/original.py",
    }

    first = client.post(
        "/api/project-memory/activity-events", json=original
    )
    assert first.status_code == 200, first.text

    conflicting = {
        **original,
        "summary": "Conflicting content",
        "file_path": "src/conflicting.py",
    }
    conflict = client.post(
        "/api/project-memory/activity-events", json=conflicting
    )
    assert conflict.status_code == 409

    db = project_memory.connect()
    try:
        rows = db.execute("""
            SELECT COUNT(*) AS total
            FROM project_activity_events
            WHERE producer_id=? AND idempotency_key=?
        """, ("rollback-observer", "rollback-key-001")).fetchone()

        assert rows["total"] == 1

        stored = db.execute("""
            SELECT summary, file_path
            FROM project_activity_events
            WHERE event_id=?
        """, (first.json()["event_id"],)).fetchone()

        assert stored["summary"] == "Original event"
        assert stored["file_path"] == "src/original.py"
    finally:
        db.close()

def test_project_director_v2_original_event_replays_after_conflict(
    monkeypatch, tmp_path
):
    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB", str(tmp_path / "retry-after-conflict.sqlite3")
    )

    original = {
        "schema_version": 2,
        "event_type": "tool_call",
        "source": "agent_connector",
        "summary": "Original invocation",
        "producer_id": "retry-observer",
        "idempotency_key": "retry-key-001",
        "tool_name": "read_file",
    }

    first = client.post(
        "/api/project-memory/activity-events", json=original
    )
    assert first.status_code == 200, first.text

    conflicting = {
        **original,
        "summary": "Different invocation",
    }
    conflict = client.post(
        "/api/project-memory/activity-events", json=conflicting
    )
    assert conflict.status_code == 409

    retry = client.post(
        "/api/project-memory/activity-events", json=original
    )
    assert retry.status_code == 200, retry.text
    assert retry.json()["duplicate"] is True
    assert retry.json()["event_id"] == first.json()["event_id"]
    assert retry.json()["id"] == first.json()["id"]

    snapshot = client.get("/api/project-memory").json()
    assert len(snapshot["activity_events"]) == 1


def test_project_director_v2_concurrent_first_connection_migrates_legacy_db(
    monkeypatch, tmp_path
):
    import sqlite3
    import uuid
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from app import project_memory

    database = tmp_path / "concurrent-first-migration.sqlite3"
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(database))

    legacy = sqlite3.connect(database)
    legacy.execute("""
        CREATE TABLE project_activity_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            source TEXT NOT NULL,
            summary TEXT NOT NULL,
            work_item_id TEXT,
            actor_type TEXT NOT NULL,
            actor_id TEXT,
            session_id TEXT,
            runtime_id TEXT,
            model_id TEXT,
            process_pid INTEGER,
            gpu_uuid TEXT,
            confidence REAL NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    historical = [
        ("file_changed", "legacy_a", "Historical A", "system",
         1.0, '{"legacy":"a"}', "2025-01-01T00:00:00+00:00"),
        ("tool_call", "legacy_b", "Historical B", "agent",
         0.9, '{"legacy":"b"}', "2025-01-02T00:00:00+00:00"),
        ("decision", "legacy_c", "Historical C", "human",
         0.8, '{"legacy":"c"}', "2025-01-03T00:00:00+00:00"),
    ]

    legacy.executemany("""
        INSERT INTO project_activity_events (
            event_type, source, summary, actor_type,
            confidence, payload_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
    """, historical)
    legacy.commit()
    legacy.close()

    barrier = Barrier(2)

    def first_connect():
        barrier.wait(timeout=10)
        connection = project_memory.connect()
        try:
            return connection.execute(
                "SELECT COUNT(*) FROM project_activity_events"
            ).fetchone()[0]
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(first_connect),
            executor.submit(first_connect),
        ]
        results = [future.result(timeout=30) for future in futures]

    assert results == [3, 3]

    migrated = project_memory.connect()
    try:
        rows = migrated.execute("""
            SELECT id, event_type, source, summary, actor_type,
                   confidence, payload_json, created_at,
                   schema_version, event_id
            FROM project_activity_events
            ORDER BY id
        """).fetchall()

        assert len(rows) == 3
        event_ids = [row["event_id"] for row in rows]
        assert all(event_ids)
        assert len(set(event_ids)) == 3

        for event_id in event_ids:
            uuid.UUID(event_id)

        for index, row in enumerate(rows):
            expected = historical[index]
            assert row["event_type"] == expected[0]
            assert row["source"] == expected[1]
            assert row["summary"] == expected[2]
            assert row["actor_type"] == expected[3]
            assert row["confidence"] == expected[4]
            assert row["payload_json"] == expected[5]
            assert row["created_at"] == expected[6]
            assert row["schema_version"] == 1

        indexes = {
            row["name"]
            for row in migrated.execute(
                "PRAGMA index_list(project_activity_events)"
            )
        }
        assert "idx_activity_event_id_unique" in indexes
        assert "idx_activity_producer_idempotency" in indexes
        original_ids = list(event_ids)
    finally:
        migrated.close()

    check = project_memory.connect()
    try:
        later_ids = [
            row["event_id"]
            for row in check.execute(
                "SELECT event_id FROM project_activity_events ORDER BY id"
            ).fetchall()
        ]
        assert later_ids == original_ids
    finally:
        check.close()


def test_chat_forwards_generation_parameters_to_runtime(monkeypatch):
    import asyncio
    from app.config import RuntimeConfig

    runtime = RuntimeConfig(
        "runtime-a", "Runtime A", "http://127.0.0.1:11800", "GPU-abc"
    )
    monkeypatch.setattr("app.main.runtime_registry", lambda: [runtime])
    captured = {}

    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{
                    "message": {"role": "assistant", "content": "IA LAB OK"},
                    "finish_reason": "stop",
                }],
                "usage": {"prompt_tokens": 10, "completion_tokens": 4},
            }

    class FakeAsyncClient:
        def __init__(self, **kwargs):
            captured["timeout"] = kwargs.get("timeout")

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, json):
            captured["url"] = url
            captured["payload"] = json
            return FakeResponse()

    monkeypatch.setattr("app.main.httpx.AsyncClient", FakeAsyncClient)
    response = client.post("/api/chat/completions", json={
        "runtime_id": "runtime-a",
        "model": "default",
        "messages": [{"role": "user", "content": "test"}],
        "temperature": 0.3,
        "top_p": 0.9,
        "top_k": 32,
        "min_p": 0.04,
        "repeat_penalty": 1.08,
        "max_tokens": 512,
    })

    assert response.status_code == 200, response.text
    assert captured["url"] == "http://127.0.0.1:11800/v1/chat/completions"
    assert captured["payload"] == {
        "model": "default",
        "messages": [{"role": "user", "content": "test"}],
        "temperature": 0.3,
        "top_p": 0.9,
        "top_k": 32,
        "min_p": 0.04,
        "repeat_penalty": 1.08,
        "max_tokens": 512,
        "stream": False,
    }
    assert response.json()["response"]["choices"][0]["message"]["content"] == "IA LAB OK"


def test_chat_generation_parameters_are_range_validated():
    base = {
        "runtime_id": "runtime-a",
        "messages": [{"role": "user", "content": "test"}],
    }
    invalid = [
        {"top_p": 0},
        {"top_p": 1.01},
        {"top_k": -1},
        {"top_k": 1001},
        {"min_p": -0.01},
        {"min_p": 1.01},
        {"repeat_penalty": 0},
        {"repeat_penalty": 2.01},
    ]
    for override in invalid:
        response = client.post(
            "/api/chat/completions",
            json={**base, **override},
        )
        assert response.status_code == 422, (override, response.text)


def test_chat_generation_parameters_default_to_llama_cpp_baseline(monkeypatch):
    from app.config import RuntimeConfig

    runtime = RuntimeConfig(
        "runtime-a", "Runtime A", "http://127.0.0.1:11800", "GPU-abc"
    )
    monkeypatch.setattr("app.main.runtime_registry", lambda: [runtime])
    captured = {}

    class FakeResponse:
        status_code = 200
        def raise_for_status(self):
            return None
        def json(self):
            return {"choices": [{"message": {"content": "ok"}}]}

    class FakeAsyncClient:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return None
        async def post(self, url, json):
            captured.update(json)
            return FakeResponse()

    monkeypatch.setattr("app.main.httpx.AsyncClient", FakeAsyncClient)
    response = client.post("/api/chat/completions", json={
        "runtime_id": "runtime-a",
        "messages": [{"role": "user", "content": "test"}],
    })
    assert response.status_code == 200, response.text
    assert captured["top_p"] == 0.95
    assert captured["top_k"] == 40
    assert captured["min_p"] == 0.05
    assert captured["repeat_penalty"] == 1.0



def test_project_director_rejects_invalid_schedule_date(monkeypatch, tmp_path):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "schedule.sqlite3"))
    response = client.get("/api/project-memory")
    item_id = response.json()["items"][0]["item_id"]
    update = client.put(
        f"/api/project-memory/items/{item_id}",
        json={"planned_start": "11-12-2026"},
    )
    assert update.status_code == 422
    assert "YYYY-MM-DD" in update.json()["detail"]


def test_project_director_rejects_finish_before_start(monkeypatch, tmp_path):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "schedule.sqlite3"))
    response = client.get("/api/project-memory")
    item_id = response.json()["items"][0]["item_id"]
    update = client.put(
        f"/api/project-memory/items/{item_id}",
        json={
            "planned_start": "2026-12-15",
            "planned_finish": "2026-12-11",
        },
    )
    assert update.status_code == 422
    assert "fin" in update.json()["detail"]


def test_project_director_rejects_unknown_dependency(monkeypatch, tmp_path):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "schedule.sqlite3"))
    response = client.get("/api/project-memory")
    item_id = response.json()["items"][0]["item_id"]
    update = client.put(
        f"/api/project-memory/items/{item_id}",
        json={"dependencies": ["missing/module/task"]},
    )
    assert update.status_code == 422
    assert "inexistentes" in update.json()["detail"]


def test_project_director_rejects_dependency_cycle(monkeypatch, tmp_path):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "schedule.sqlite3"))
    response = client.get("/api/project-memory")
    items = response.json()["items"]
    first_id, second_id = items[0]["item_id"], items[1]["item_id"]

    first = client.put(
        f"/api/project-memory/items/{first_id}",
        json={"dependencies": [second_id]},
    )
    assert first.status_code == 200

    second = client.put(
        f"/api/project-memory/items/{second_id}",
        json={"dependencies": [first_id]},
    )
    assert second.status_code == 422
    assert "ciclo" in second.json()["detail"]



def test_project_schedule_uses_calendar_day_cpm_and_finds_critical_path():
    result = calculate_project_schedule([
        {"item_id": "a", "status": "planned", "duration_days": 3, "dependencies": []},
        {"item_id": "b", "status": "planned", "duration_days": 4, "dependencies": ["a"]},
        {"item_id": "c", "status": "planned", "duration_days": 2, "dependencies": ["a"]},
        {"item_id": "d", "status": "planned", "duration_days": 1, "dependencies": ["b", "c"]},
    ])

    assert result["complete"] is True
    assert result["duration_unit"] == "calendar_days_inclusive"
    assert result["project_duration_days"] == 8
    assert result["critical_path"] == ["a", "b", "d"]
    metrics = {item["item_id"]: item for item in result["items"]}
    assert metrics["c"]["total_float_days"] == 2
    assert metrics["b"]["total_float_days"] == 0


def test_project_schedule_derives_inclusive_duration_from_planned_dates():
    result = calculate_project_schedule([
        {
            "item_id": "dated",
            "status": "planned",
            "duration_days": None,
            "planned_start": "2026-12-01",
            "planned_finish": "2026-12-03",
            "dependencies": [],
        },
    ])

    assert result["complete"] is True
    assert result["project_duration_days"] == 3
    assert result["items"][0]["duration_days"] == 3


def test_project_schedule_refuses_to_invent_missing_durations():
    result = calculate_project_schedule([
        {"item_id": "known", "status": "planned", "duration_days": 2, "dependencies": []},
        {"item_id": "unknown", "status": "planned", "duration_days": None, "dependencies": ["known"]},
    ])

    assert result["complete"] is False
    assert result["project_duration_days"] is None
    assert result["critical_path"] == []
    assert result["missing_duration_items"] == ["unknown"]
    assert result["items"] == []


def test_project_schedule_excludes_discarded_items_from_active_network():
    result = calculate_project_schedule([
        {"item_id": "active", "status": "planned", "duration_days": 2, "dependencies": []},
        {"item_id": "discarded", "status": "discarded", "duration_days": None, "dependencies": []},
    ])

    assert result["complete"] is True
    assert result["project_duration_days"] == 2
    assert [item["item_id"] for item in result["items"]] == ["active"]



def test_project_schedule_reports_connected_path_and_parallel_critical_items():
    result = calculate_project_schedule([
        {"item_id": "a", "status": "planned", "duration_days": 2, "dependencies": []},
        {"item_id": "b", "status": "planned", "duration_days": 2, "dependencies": []},
        {"item_id": "c", "status": "planned", "duration_days": 1, "dependencies": ["a"]},
        {"item_id": "d", "status": "planned", "duration_days": 1, "dependencies": ["b"]},
    ])

    assert result["complete"] is True
    assert result["critical_path"] == ["a", "c"]
    assert result["critical_items"] == ["a", "b", "c", "d"]


def test_schedule_variance_reports_actual_date_deltas_and_new_items():
    baseline = {
        "baseline_id": "base-1",
        "name": "Approved plan",
        "items": [{
            "item_id": "task-a", "task": "Task A",
            "planned_start": "2026-12-01", "planned_finish": "2026-12-05",
            "milestone": False,
        }],
    }
    current = [
        {
            "item_id": "task-a", "task": "Task A", "status": "finished",
            "actual_start": "2026-12-03", "actual_finish": "2026-12-08",
            "milestone": False,
        },
        {
            "item_id": "task-b", "task": "Task B", "status": "planned",
            "actual_start": "", "actual_finish": "", "milestone": True,
        },
    ]

    result = build_schedule_variance(baseline, current, date.fromisoformat("2026-12-10"))
    rows = {item["item_id"]: item for item in result["items"]}

    assert rows["task-a"]["state"] == "finished"
    assert rows["task-a"]["start_variance_days"] == 2
    assert rows["task-a"]["finish_variance_days"] == 3
    assert rows["task-b"]["state"] == "new_after_baseline"
    assert result["counts"]["new_after_baseline"] == 1


def test_schedule_variance_marks_unstarted_work_past_baseline_start_as_delayed():
    baseline = {
        "baseline_id": "base-2", "name": "Approved plan",
        "items": [{
            "item_id": "task-a", "task": "Task A",
            "planned_start": "2026-12-01", "planned_finish": "2026-12-05",
            "milestone": True,
        }],
    }
    current = [{
        "item_id": "task-a", "task": "Task A", "status": "planned",
        "actual_start": "", "actual_finish": "", "milestone": True,
    }]

    result = build_schedule_variance(baseline, current, date.fromisoformat("2026-12-03"))

    assert result["items"][0]["state"] == "start_delayed"
    assert result["items"][0]["start_variance_days"] is None


def test_schedule_baseline_requires_all_active_planned_dates(monkeypatch, tmp_path):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "baseline.sqlite3"))
    client.get("/api/project-memory")
    response = client.post("/api/project-memory/schedule/baselines", json={"name": "Approved v1"})
    assert response.status_code == 422
    assert "No hay actividades con fechas completas" in response.json()["detail"]["message"]


def test_schedule_baseline_is_immutable_snapshot_and_variance_uses_approved_dates(monkeypatch, tmp_path):
    database = tmp_path / "baseline.sqlite3"
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(database))
    snapshot = client.get("/api/project-memory").json()
    with sqlite3.connect(database) as db:
        db.execute(
            "UPDATE project_items SET planned_start=?, planned_finish=?, duration_days=NULL, dependencies_json='[]'",
            ("2026-12-01", "2026-12-03"),
        )
        db.commit()

    created = client.post(
        "/api/project-memory/schedule/baselines",
        json={"name": "Baseline aprobada v1", "note": "Congelación de prueba"},
    )
    assert created.status_code == 200, created.text
    baseline = created.json()
    assert baseline["immutable"] is True
    assert baseline["item_count"] == len(snapshot["items"])

    target_id = snapshot["items"][0]["item_id"]
    updated = client.put(
        f"/api/project-memory/items/{target_id}",
        json={"planned_start": "2026-12-02", "planned_finish": "2026-12-04",
              "actual_start": "2026-12-02", "actual_finish": "2026-12-05"},
    )
    assert updated.status_code == 200, updated.text

    variance = client.get(
        f"/api/project-memory/schedule/baselines/{baseline['baseline_id']}/variance"
    )
    assert variance.status_code == 200, variance.text
    row = next(item for item in variance.json()["items"] if item["item_id"] == target_id)
    assert row["baseline_start"] == "2026-12-01"
    assert row["baseline_finish"] == "2026-12-03"
    assert row["actual_start"] == "2026-12-02"
    assert row["actual_finish"] == "2026-12-05"
    assert row["start_variance_days"] == 1
    assert row["finish_variance_days"] == 2


def test_schedule_variance_does_not_misclassify_previously_excluded_work_as_new():
    baseline = {
        "baseline_id": "base-3", "name": "Scoped baseline",
        "excluded_item_ids": ["task-b"],
        "items": [{
            "item_id": "task-a", "task": "Task A",
            "planned_start": "2026-12-01", "planned_finish": "2026-12-02",
            "milestone": False,
        }],
    }
    current = [
        {"item_id": "task-a", "task": "Task A", "status": "planned",
         "actual_start": "", "actual_finish": "", "milestone": False},
        {"item_id": "task-b", "task": "Task B", "status": "planned",
         "actual_start": "", "actual_finish": "", "milestone": False},
        {"item_id": "task-c", "task": "Task C", "status": "planned",
         "actual_start": "", "actual_finish": "", "milestone": False},
    ]

    result = build_schedule_variance(baseline, current, date.fromisoformat("2026-11-30"))

    assert result["counts"]["new_after_baseline"] == 1
    assert [row["item_id"] for row in result["items"] if row["state"] == "new_after_baseline"] == ["task-c"]


def test_schedule_variance_distinguishes_start_delay_from_finish_overrun():
    baseline = {
        "baseline_id": "base-4", "name": "Approved",
        "items": [
            {"item_id": "not-started", "task": "Not started",
             "planned_start": "2026-12-01", "planned_finish": "2026-12-05", "milestone": False},
            {"item_id": "started", "task": "Started",
             "planned_start": "2026-12-01", "planned_finish": "2026-12-05", "milestone": False},
        ],
    }
    current = [
        {"item_id": "not-started", "task": "Not started", "status": "planned",
         "actual_start": "", "actual_finish": "", "milestone": False},
        {"item_id": "started", "task": "Started", "status": "in_progress",
         "actual_start": "2026-12-02", "actual_finish": "", "milestone": False},
    ]

    result = build_schedule_variance(baseline, current, date.fromisoformat("2026-12-10"))
    states = {row["item_id"]: row["state"] for row in result["items"]}

    assert states["not-started"] == "finish_overdue"
    assert states["started"] == "in_progress_overdue"
    assert result["counts"]["finish_overdue"] == 1
    assert result["counts"]["in_progress_overdue"] == 1


def test_schedule_baseline_sha256_detects_snapshot_tampering(monkeypatch, tmp_path):
    database = tmp_path / "tampered-baseline.sqlite3"
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(database))
    client.get("/api/project-memory")
    with sqlite3.connect(database) as db:
        db.execute(
            "UPDATE project_items SET planned_start=?, planned_finish=?, duration_days=NULL, dependencies_json='[]'",
            ("2026-12-01", "2026-12-02"),
        )
        db.commit()

    created = client.post(
        "/api/project-memory/schedule/baselines",
        json={"name": "Integrity test"},
    )
    assert created.status_code == 200, created.text
    assert len(created.json()["snapshot_sha256"]) == 64

    with sqlite3.connect(database) as db:
        row = db.execute(
            "SELECT snapshot_json FROM project_schedule_baselines WHERE baseline_id=?",
            (created.json()["baseline_id"],),
        ).fetchone()
        altered = row[0].replace("2026-12-01", "2026-12-09", 1)
        db.execute(
            "UPDATE project_schedule_baselines SET snapshot_json=? WHERE baseline_id=?",
            (altered, created.json()["baseline_id"]),
        )
        db.commit()

    response = client.get(
        f"/api/project-memory/schedule/baselines/{created.json()['baseline_id']}/variance"
    )
    assert response.status_code == 409
    assert "SHA-256" in response.json()["detail"]


def test_activity_ingest_endpoint_fails_closed_without_configured_token(monkeypatch):
    monkeypatch.delenv("IA_LAB_ACTIVITY_INGEST_TOKEN", raising=False)
    response = client.post("/api/project-memory/activity-events", json={"event_type": "test", "source": "test", "summary": "test"})
    assert response.status_code == 503


def test_activity_ingest_endpoint_rejects_missing_or_invalid_bearer(monkeypatch):
    monkeypatch.setenv("IA_LAB_ACTIVITY_INGEST_TOKEN", "s" * 43)
    payload = {"event_type": "test", "source": "test", "summary": "test"}
    missing = client.post("/api/project-memory/activity-events", json=payload)
    invalid = client.post("/api/project-memory/activity-events", json=payload, headers={"Authorization": "Bearer " + "x" * 43})
    assert missing.status_code == 401
    assert invalid.status_code == 401


def test_activity_ingest_endpoint_accepts_configured_bearer(monkeypatch, tmp_path):
    monkeypatch.setenv("IA_LAB_ACTIVITY_INGEST_TOKEN", "s" * 43)
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "authenticated-ledger.sqlite3"))
    response = client.post("/api/project-memory/activity-events", json={"event_type": "authenticated_test", "source": "test", "summary": "authorized"}, headers={"Authorization": "Bearer " + "s" * 43})
    assert response.status_code == 200
    assert response.json()["recorded"] is True
