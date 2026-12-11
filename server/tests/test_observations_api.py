import subprocess

from fastapi.testclient import TestClient

from app.main import app


def make_git_repository(path):
    path.mkdir()
    subprocess.run(["git", "init", str(path)], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(path), "config", "user.email", "ia-lab-test@example.invalid"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(path), "config", "user.name", "IA-LAB Tests"],
        check=True,
        capture_output=True,
    )
    tracked = path / "tracked.txt"
    tracked.write_text("initial\n", encoding="utf-8")
    subprocess.run(
        ["git", "-C", str(path), "add", "tracked.txt"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(path), "commit", "-m", "initial"],
        check=True,
        capture_output=True,
    )
    tracked.write_text("modified\n", encoding="utf-8")
    return path


def test_observation_status_is_explicit_and_does_not_scan():
    with TestClient(app) as client:
        response = client.get("/api/observations/status")

    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "observation-service"
    assert body["available"] is True
    assert body["automatic_collection"] is False
    assert body["automatic_scanning"] is False


def test_connectors_endpoint_returns_registered_connectors():
    with TestClient(app) as client:
        response = client.get("/api/observations/connectors")

    assert response.status_code == 200
    assert "connectors" in response.json()
    assert isinstance(response.json()["connectors"], list)


def test_collect_unknown_connector_returns_404():
    with TestClient(app) as client:
        response = client.post(
            "/api/observations/connectors/__missing_test_connector__/collect"
        )

    assert response.status_code == 404


def test_local_observer_requires_configured_root(monkeypatch):
    monkeypatch.delenv("IA_LAB_OBSERVER_ROOT", raising=False)

    with TestClient(app) as client:
        scan = client.post("/api/observations/local-observer/scan")
        persist = client.post("/api/observations/local-observer/persist")

    assert scan.status_code == 409
    assert persist.status_code == 409


def test_local_observer_scan_endpoint_returns_read_only_evidence(
    tmp_path, monkeypatch
):
    repository = make_git_repository(tmp_path / "repo")
    monkeypatch.setenv("IA_LAB_OBSERVER_ROOT", str(repository))

    with TestClient(app) as client:
        response = client.post("/api/observations/local-observer/scan")

    assert response.status_code == 200
    body = response.json()
    assert body["observer"] == "local_observer"
    assert body["read_only"] is True
    assert body["events_count"] >= 1
    assert body["git_head"]


def test_local_observer_persist_endpoint_records_events(
    tmp_path, monkeypatch
):
    repository = make_git_repository(tmp_path / "repo")
    monkeypatch.setenv("IA_LAB_OBSERVER_ROOT", str(repository))
    monkeypatch.setenv(
        "IA_LAB_MEMORY_DB",
        str(tmp_path / "observation-ledger.sqlite3"),
    )

    with TestClient(app) as client:
        first = client.post("/api/observations/local-observer/persist")
        second = client.post("/api/observations/local-observer/persist")

    assert first.status_code == 200
    assert second.status_code == 200

    first_body = first.json()
    second_body = second.json()

    assert first_body["read_only"] is True
    assert first_body["persistence"]["status"] == "completed"
    assert first_body["persistence"]["recorded_count"] >= 1
    assert second_body["persistence"]["status"] == "completed"
    assert second_body["persistence"]["duplicate_count"] >= 1


def test_observation_service_unavailable_returns_503(monkeypatch):
    monkeypatch.setattr(app.state, "observation_service", None)

    with TestClient(app) as client:
        response = client.get("/api/observations/status")

    assert response.status_code == 503
