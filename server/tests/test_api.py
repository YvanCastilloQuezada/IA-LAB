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


def test_gpu_snapshot_preserves_device_when_optional_metrics_are_unavailable(monkeypatch):
    class Completed:
        returncode = 0
        stderr = ""
        stdout = (
            "GPU-abc, NVIDIA Test GPU, 12288, 1024, 11264, N/A, 45, 595.99\n"
            "GPU-def, NVIDIA Second GPU, 4096, 512, 3584, 12, N/A, 595.99\n"
        )

    monkeypatch.setattr("app.system.shutil.which", lambda _: "/usr/bin/nvidia-smi")
    monkeypatch.setattr("app.system.subprocess.run", lambda *args, **kwargs: Completed())
    result = read_gpu_snapshot()

    assert result["available"] is True
    assert len(result["devices"]) == 2
    assert result["devices"][0]["uuid"] == "GPU-abc"
    assert result["devices"][0]["utilization_percent"] is None
    assert result["devices"][1]["temperature_c"] is None
    assert result["devices"][1]["memory_total_mib"] == 4096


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
        }],
    })
    response = client.get("/api/system/gpus")
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "nvidia-smi"
    assert body["devices"][0]["uuid"] == "GPU-abc"
    assert body["devices"][0]["driver_version"] == "595.99"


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
