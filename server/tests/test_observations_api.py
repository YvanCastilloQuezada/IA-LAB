import subprocess

from fastapi.testclient import TestClient

from app.main import app
from app.local_observer_outbox import SQLiteEventOutbox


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


def test_inbox_status_endpoint_exposes_read_only_capacity_without_paths(tmp_path, monkeypatch):
    from app.agent_connectors.sqlite_inbox import SQLiteObservationInbox

    inbox = SQLiteObservationInbox(
        tmp_path / "private-inbox.sqlite3",
        max_pending_global=5,
        max_pending_per_connector=2,
    )
    monkeypatch.setattr(app.state, "observation_inbox", inbox)

    with TestClient(app) as client:
        response = client.get("/api/observations/inbox/status")

    assert response.status_code == 200
    body = response.json()
    assert body["available"] is True
    assert body["automatic_capture"] is False
    assert body["limits"] == {
        "max_pending_global": 5,
        "max_pending_per_connector": 2,
        "busy_timeout_ms": 10_000,
    }
    assert body["queue"]["pending"] == 0
    assert body["capacity"]["max_pending"] == 5
    assert "database_path" not in body
    assert "private-inbox.sqlite3" not in response.text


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


def test_local_observer_persist_endpoint_enqueues_events_idempotently(
    tmp_path, monkeypatch
):
    repository = make_git_repository(tmp_path / "repo")
    monkeypatch.setenv("IA_LAB_OBSERVER_ROOT", str(repository))

    outbox = SQLiteEventOutbox(tmp_path / "observation-outbox.sqlite3")
    monkeypatch.setattr(app.state.observation_service, "outbox", outbox)

    with TestClient(app) as client:
        first = client.post("/api/observations/local-observer/persist")
        second = client.post("/api/observations/local-observer/persist")

    assert first.status_code == 200
    assert second.status_code == 200

    first_body = first.json()
    second_body = second.json()

    first_persistence = first_body["persistence"]
    second_persistence = second_body["persistence"]

    assert first_body["read_only"] is True
    assert first_persistence["status"] == "completed"
    assert first_persistence["attempted_count"] >= 1
    assert first_persistence["queued_count"] >= 1
    assert first_persistence["recorded_count"] == 0
    assert first_persistence["duplicate_count"] == 0

    assert second_persistence["status"] == "completed"
    assert second_persistence["queued_count"] == 0
    assert second_persistence["duplicate_count"] >= 1
    assert second_persistence["recorded_count"] == 0

    first_receipt = first_persistence["receipts"][0]
    second_receipt = second_persistence["receipts"][0]

    assert first_receipt["status"] == "queued"
    assert second_receipt["status"] == "duplicate"
    assert first_receipt["outbox_id"] == second_receipt["outbox_id"]
    assert first_receipt["event_id"] is None
    assert second_receipt["event_id"] is None

    stats = outbox.get_stats()
    assert stats["pending"] == 1
    assert stats["total"] == 1
    assert stats["delivered"] == 0


def test_observation_service_unavailable_returns_503(monkeypatch):
    monkeypatch.setattr(app.state, "observation_service", None)

    with TestClient(app) as client:
        response = client.get("/api/observations/status")

    assert response.status_code == 503
