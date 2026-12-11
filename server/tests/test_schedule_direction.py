from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _seed_delayed_chain(monkeypatch, tmp_path):
    monkeypatch.setenv("IA_LAB_MEMORY_DB", str(tmp_path / "direction.sqlite3"))
    items = client.get("/api/project-memory").json()["items"]
    ids = [item["item_id"] for item in items[:3]]
    for index, item_id in enumerate(ids):
        if index == 0:
            start_date = date.today() - timedelta(days=8)
        else:
            start_date = date.today() + timedelta(days=1 + (index - 1) * 3)
        start = start_date.isoformat()
        finish = (start_date + timedelta(days=2)).isoformat()
        body = {
            "planned_start": start,
            "planned_finish": finish,
            "duration_days": 3,
            "dependencies": ids[:index],
            "status": "planned",
        }
        response = client.put(f"/api/project-memory/items/{item_id}", json=body)
        assert response.status_code == 200, response.text
    baseline = client.post("/api/project-memory/schedule/baselines", json={
        "name": "Direction test baseline", "note": "fixture"
    })
    assert baseline.status_code == 200, baseline.text
    return ids, baseline.json()["baseline_id"]


def test_direction_proposal_detects_downstream_and_critical_impact(monkeypatch, tmp_path):
    ids, baseline_id = _seed_delayed_chain(monkeypatch, tmp_path)
    response = client.post(f"/api/project-memory/schedule/baselines/{baseline_id}/proposals")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["analysis"]["delayed_trigger_count"] == 1
    assert body["analysis"]["impacted_item_count"] == 3
    assert body["analysis"]["critical_path_affected"] is True
    assert {item["item_id"] for item in body["impacted_items"]} == set(ids)
    assert body["rescheduling_scenarios"][0]["candidate_dates"] is None
    assert body["rescheduling_scenarios"][0]["status"] == "requires_additional_inputs"


def test_direction_proposal_does_not_change_schedule_and_decision_does_not_apply(monkeypatch, tmp_path):
    ids, baseline_id = _seed_delayed_chain(monkeypatch, tmp_path)
    before = client.get("/api/project-memory").json()["items"]
    planned_before = {item["item_id"]: (item["planned_start"], item["planned_finish"]) for item in before}
    created = client.post(f"/api/project-memory/schedule/baselines/{baseline_id}/proposals")
    assert created.status_code == 200
    proposal_id = created.json()["proposal_id"]
    decision = client.post(
        f"/api/project-memory/schedule/proposals/{proposal_id}/decision",
        json={"decision": "approved", "rationale": "Aprobación del análisis únicamente"},
    )
    assert decision.status_code == 200
    assert decision.json()["schedule_applied"] is False
    after = client.get("/api/project-memory").json()["items"]
    planned_after = {item["item_id"]: (item["planned_start"], item["planned_finish"]) for item in after}
    assert planned_after == planned_before
    assert all(planned_after[item_id] == planned_before[item_id] for item_id in ids)


def test_direction_proposal_is_immutable_and_decision_is_one_shot(monkeypatch, tmp_path):
    _, baseline_id = _seed_delayed_chain(monkeypatch, tmp_path)
    created = client.post(f"/api/project-memory/schedule/baselines/{baseline_id}/proposals")
    assert created.status_code == 200
    proposal_id = created.json()["proposal_id"]
    first = client.post(
        f"/api/project-memory/schedule/proposals/{proposal_id}/decision",
        json={"decision": "rejected", "rationale": "Faltan datos"},
    )
    second = client.post(
        f"/api/project-memory/schedule/proposals/{proposal_id}/decision",
        json={"decision": "approved", "rationale": "Cambio"},
    )
    detail = client.get(f"/api/project-memory/schedule/proposals/{proposal_id}")
    assert first.status_code == 200
    assert second.status_code == 409
    assert detail.status_code == 200
    assert detail.json()["decision"]["decision"] == "rejected"
    assert detail.json()["snapshot_sha256"] == created.json()["snapshot_sha256"]
