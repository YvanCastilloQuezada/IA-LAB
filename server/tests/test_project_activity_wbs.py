from fastapi.testclient import TestClient

from app.main import app
from app.project_memory import ActivityEventInput, persist_activity_event


def _record_event(work_item_id=None, summary="observed activity"):
    return persist_activity_event(ActivityEventInput(
        event_type="agent_observation",
        source="lo05-test",
        summary=summary,
        work_item_id=work_item_id,
        actor_type="agent",
        actor_id="test-agent",
        payload={"evidence_status": "observed"},
    ))


def test_wbs_activity_endpoint_returns_only_linked_events_without_changing_task(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "project.sqlite3"))
    with TestClient(app) as client:
        items = client.get("/api/project-memory").json()["items"]
        item_id = items[0]["item_id"]
        status_before = items[0]["status"]

        first = _record_event(item_id, "first linked observation")
        _record_event(None, "unlinked observation")
        second = _record_event(item_id, "second linked observation")

        response = client.get(f"/api/project-memory/items/{item_id}/activity")

        assert response.status_code == 200, response.text
        body = response.json()
        assert body["work_item"]["item_id"] == item_id
        assert body["work_item"]["status"] == status_before
        assert body["count"] == 2
        assert [event["summary"] for event in body["events"]] == [
            "second linked observation",
            "first linked observation",
        ]
        assert {event["event_id"] for event in body["events"]} == {
            first["event_id"], second["event_id"],
        }
        assert body["events"][0]["payload"] == {"evidence_status": "observed"}
        assert client.get("/api/project-memory").json()["items"][0]["status"] == status_before


def test_wbs_activity_endpoint_uses_stable_id_cursor_pagination(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "project.sqlite3"))
    with TestClient(app) as client:
        item_id = client.get("/api/project-memory").json()["items"][0]["item_id"]
        _record_event(item_id, "event one")
        _record_event(item_id, "event two")
        _record_event(item_id, "event three")

        first = client.get(
            f"/api/project-memory/items/{item_id}/activity",
            params={"limit": 2},
        )
        assert first.status_code == 200
        page_one = first.json()
        assert [event["summary"] for event in page_one["events"]] == [
            "event three", "event two",
        ]
        assert page_one["has_more"] is True
        assert page_one["next_before_id"] == page_one["events"][-1]["id"]

        second = client.get(
            f"/api/project-memory/items/{item_id}/activity",
            params={"limit": 2, "before_id": page_one["next_before_id"]},
        )
        assert second.status_code == 200
        page_two = second.json()
        assert [event["summary"] for event in page_two["events"]] == ["event one"]
        assert page_two["has_more"] is False
        assert page_two["next_before_id"] is None


def test_wbs_activity_endpoint_rejects_unknown_item_and_invalid_pagination(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "project.sqlite3"))
    with TestClient(app) as client:
        missing = client.get("/api/project-memory/items/missing-wbs-item/activity")
        assert missing.status_code == 404

        item_id = client.get("/api/project-memory").json()["items"][0]["item_id"]
        invalid_limit = client.get(
            f"/api/project-memory/items/{item_id}/activity",
            params={"limit": 201},
        )
        assert invalid_limit.status_code == 422

        invalid_cursor = client.get(
            f"/api/project-memory/items/{item_id}/activity",
            params={"before_id": 0},
        )
        assert invalid_cursor.status_code == 422
