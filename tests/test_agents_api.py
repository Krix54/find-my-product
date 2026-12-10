"""Tests for the direct AI Agents Hub API (/api/agents/roster and /api/agents/invoke)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone


def test_agents_roster_and_direct_invocation(test_client):
    client, _ = test_client
    now = datetime.now(timezone.utc)

    roster = client.get("/api/agents/roster")
    assert roster.status_code == 200
    data = roster.json()
    assert len(data["agents"]) == 5
    assert [a["id"] for a in data["agents"]] == [
        "intake",
        "matching",
        "verification",
        "notification",
        "recovery",
    ]
    assert data["topology"]["engine"] == "LangGraph StateGraph"

    # 1. Invoke Intake Agent directly
    intake_res = client.post(
        "/api/agents/invoke",
        json={
            "agent": "intake",
            "report_type": "lost",
            "description": "Black Sony WH-1000XM5 headphones with scratch on left hinge",
        },
    )
    assert intake_res.status_code == 200
    assert intake_res.json()["result"]["category"] == "headphones"
    assert intake_res.json()["result"]["brand"] == "Sony"

    # 2. Seed a matched pair and invoke Matching + Orchestrator + Notification directly
    client.post(
        "/api/reports",
        json={
            "report_type": "found",
            "reporter_id": "finder-1",
            "description": "Found black Sony headphones at Student Union",
            "hidden_details": {"scratches": "scratch on left hinge"},
            "time_start": (now - timedelta(hours=1)).isoformat(),
            "time_end": now.isoformat(),
            "location_name": "Student Union",
            "latitude": 37.4241,
            "longitude": -122.1704,
        },
    )
    lost = client.post(
        "/api/reports",
        json={
            "report_type": "lost",
            "reporter_id": "owner-1",
            "description": "Lost black Sony headphones at Student Union",
            "time_start": (now - timedelta(hours=2)).isoformat(),
            "time_end": (now - timedelta(hours=1)).isoformat(),
            "location_name": "Student Union",
            "latitude": 37.4242,
            "longitude": -122.1703,
        },
    ).json()
    case_id = lost["workflow"]["case_id"]

    match_res = client.post("/api/agents/invoke", json={"agent": "matching", "case_id": case_id})
    assert match_res.status_code == 200
    assert match_res.json()["result"]["match_count"] >= 1

    notif_res = client.post(
        "/api/agents/invoke",
        json={"agent": "notification", "case_id": case_id, "event": "possible_match"},
    )
    assert notif_res.status_code == 200
    assert len(notif_res.json()["result"]["dispatched"]) >= 1
