from fastapi.testclient import TestClient

from app.main import app
from app.system import read_gpu_snapshot


client = TestClient(app)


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


def test_stable_process_pids_requires_same_start_time_on_both_sides():
    from app.system import stable_process_pids

    before = {"processes": [
        {"pid": 100, "start_time_ticks": 1000},
        {"pid": 200, "start_time_ticks": 2000},
        {"pid": 300, "start_time_ticks": None},
    ]}
    after = {"processes": [
        {"pid": 100, "start_time_ticks": 1000},
        {"pid": 200, "start_time_ticks": 9000},
        {"pid": 300, "start_time_ticks": 3000},
        {"pid": 400, "start_time_ticks": 4000},
    ]}
    assert stable_process_pids(before, after) == [100]


def test_gpu_correlation_rejects_pid_match_without_stable_identity():
    from app.config import RuntimeConfig
    from app.system import correlate_runtime_gpu

    runtime = RuntimeConfig("runtime-a", "Runtime A", "http://127.0.0.1:11800", "GPU-abc")
    snapshot = {"available": True, "devices": [
        {"uuid": "GPU-abc", "processes_available": True, "processes": [{"pid": 1180}]},
    ]}
    evidence = {
        "available": True, "inspection_complete": True,
        "identity_check_performed": True, "stable_pids": [],
        "processes": [{"pid": 1180, "start_time_ticks": 2000}],
    }
    result = correlate_runtime_gpu(
        runtime, snapshot, [1180], process_pids=[1180], process_evidence=evidence,
    )
    assert result["gpu_assignment_status"] == "process_tree_incomplete"
    assert result["observed_gpu_uuid"] is None
    assert result["gpu_process_pid"] is None


def test_process_identity_check_is_incomplete_when_pid_changes_or_disappears():
    from app.system import process_identity_check_complete

    before = {
        "inspection_complete": True,
        "processes": [{"pid": 10, "start_time_ticks": 100}],
    }
    changed = {
        "inspection_complete": True,
        "processes": [{"pid": 10, "start_time_ticks": 200}],
    }
    missing = {"inspection_complete": True, "processes": []}
    assert process_identity_check_complete(before, changed) is False
    assert process_identity_check_complete(before, missing) is False


def test_process_identity_check_requires_complete_process_tree_observations():
    from app.system import process_identity_check_complete

    before = {
        "inspection_complete": False,
        "processes": [{"pid": 10, "start_time_ticks": 100}],
    }
    after = {
        "inspection_complete": True,
        "processes": [{"pid": 10, "start_time_ticks": 100}],
    }
    assert process_identity_check_complete(before, after) is False


def test_gpu_correlation_reports_process_not_found_only_after_complete_stable_check():
    from app.config import RuntimeConfig
    from app.system import correlate_runtime_gpu

    runtime = RuntimeConfig("runtime-a", "Runtime A", "http://127.0.0.1:11800", "GPU-abc")
    snapshot = {"available": True, "devices": [
        {"uuid": "GPU-abc", "processes_available": True, "processes": []},
    ]}
    evidence = {
        "available": True, "inspection_complete": True,
        "identity_check_performed": True, "identity_check_complete": True,
        "stable_pids": [1180], "processes": [{"pid": 1180, "start_time_ticks": 100}],
    }
    result = correlate_runtime_gpu(
        runtime, snapshot, [1180], process_pids=[1180], process_evidence=evidence,
    )
    assert result["gpu_assignment_status"] == "process_not_found"
