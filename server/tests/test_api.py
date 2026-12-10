from fastapi.testclient import TestClient

from app.main import app, read_gpus


client = TestClient(app)


def test_health_contract():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["service"] == "ia-lab-api"


def test_gpu_contract_is_explicit_when_unavailable(monkeypatch):
    monkeypatch.setattr("app.main.shutil.which", lambda _: None)
    result = read_gpus()
    assert result["available"] is False
    assert result["devices"] == []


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
