"""Edge-case tests for health, time implausibility, manual case linking, and notification read state."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone


def test_health_and_error_handling_and_notifications_read(test_client):
    client, _ = test_client
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/cases/nonexistent-id").status_code == 404
    assert client.post("/api/reports/analyze-image", json={"photo_base64": "not-valid-base64"}).status_code == 400


def test_time_implausibility_and_manual_link_and_read_notif(test_client):
    client, _ = test_client
    now = datetime.now(timezone.utc)

    # Found 10 hours BEFORE reported loss -> low time plausibility
    found = client.post(
        "/api/reports",
        json={
            "report_type": "found",
            "reporter_id": "finder-1",
            "description": "Found black leather wallet at Engineering Hall",
            "hidden_details": {"contents": "campus transit card"},
            "time_start": (now - timedelta(hours=12)).isoformat(),
            "time_end": (now - timedelta(hours=11)).isoformat(),
            "location_name": "Engineering Hall",
            "latitude": 37.4282,
            "longitude": -122.1731,
        },
    ).json()["item"]

    lost = client.post(
        "/api/reports",
        json={
            "report_type": "lost",
            "reporter_id": "owner-1",
            "description": "Lost black leather wallet at Engineering Hall",
            "time_start": (now - timedelta(hours=2)).isoformat(),
            "time_end": (now - timedelta(hours=1)).isoformat(),
            "location_name": "Engineering Hall",
            "latitude": 37.4282,
            "longitude": -122.1731,
        },
    ).json()

    case_id = lost["workflow"]["case_id"]
    linked = client.post(
        f"/api/cases/{case_id}/link/{found['id']}",
        headers={"X-User-Id": "staff-1", "X-User-Role": "staff"},
    )
    assert linked.status_code == 200
    assert linked.json()["time_plausibility"] < 0.3

    notifs = client.get("/api/notifications?user_id=owner-1").json()
    assert len(notifs) >= 1
    mark = client.post(f"/api/notifications/{notifs[0]['id']}/read")
    assert mark.status_code == 200
    assert mark.json()["is_read"] is True
