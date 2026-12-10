"""Tests for multimodal matching (CLIP + text + time + geo distance) and LangGraph orchestration."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from tests.conftest import make_test_image_b64


def test_langgraph_matching_pipeline(test_client):
    client, _ = test_client
    now = datetime.now(timezone.utc)
    shared_img = make_test_image_b64((20, 25, 35))

    # 1. Finder submits black backpack at Main Library
    found_resp = client.post(
        "/api/reports",
        json={
            "report_type": "found",
            "reporter_id": "finder-1",
            "description": "Black Herschel canvas backpack found on 2nd floor",
            "hidden_details": {
                "contents": "green spiral notebook and silver calculator",
                "stickers": "rocket sticker inside front pocket",
            },
            "time_start": (now - timedelta(hours=1)).isoformat(),
            "time_end": now.isoformat(),
            "location_name": "Main Library",
            "latitude": 37.4275,
            "longitude": -122.1697,
            "photo_base64": shared_img,
        },
    )
    assert found_resp.status_code == 200

    # 2. Owner reports lost black backpack nearby 2 hours earlier -> LangGraph should propose Possible match
    lost_resp = client.post(
        "/api/reports",
        json={
            "report_type": "lost",
            "reporter_id": "owner-1",
            "description": "Lost my black Herschel backpack near Main Library study desks",
            "time_start": (now - timedelta(hours=3)).isoformat(),
            "time_end": (now - timedelta(hours=2)).isoformat(),
            "location_name": "Main Library",
            "latitude": 37.4276,
            "longitude": -122.1696,
            "photo_base64": shared_img,
        },
    )
    assert lost_resp.status_code == 200
    wf = lost_resp.json()["workflow"]
    assert wf["case_state"] == "Possible match"
    case_id = wf["case_id"]

    case_data = client.get(f"/api/cases/{case_id}", headers={"X-User-Id": "owner-1", "X-User-Role": "owner"}).json()
    assert case_data["state"] == "Possible match"
    assert case_data["match_score"] >= 0.70
    assert case_data["image_similarity"] >= 0.90
    assert case_data["distance_meters"] < 50
    assert len(case_data["match_reasons"]) >= 4
    # Before verification, claimant still cannot see found photo or hidden details
    assert case_data["found_item"]["photo_url"] is None
    assert case_data["found_item"]["photo_masked"] is True

    # Owner received both in-app notification & email alert
    notifs = client.get("/api/notifications?user_id=owner-1").json()
    emails = client.get("/api/emails?recipient_email=maya@campus.edu").json()
    assert len(notifs) >= 1
    assert len(emails) >= 1


def test_found_product_auto_reports_to_owner(test_client):
    client, _ = test_client
    now = datetime.now(timezone.utc)

    # 1. Owner reports lost item first (Open)
    lost = client.post(
        "/api/reports",
        json={
            "report_type": "lost",
            "reporter_id": "owner-1",
            "description": "Lost silver Apple MacBook charger in Science Auditorium",
            "time_start": (now - timedelta(hours=3)).isoformat(),
            "time_end": (now - timedelta(hours=2)).isoformat(),
            "location_name": "Science Auditorium",
            "latitude": 37.4260,
            "longitude": -122.1715,
        },
    ).json()
    assert lost["workflow"]["case_state"] == "Open"

    # 2. Finder submits matching found product -> MUST auto-report to owner!
    found = client.post(
        "/api/reports",
        json={
            "report_type": "found",
            "reporter_id": "finder-1",
            "description": "Found silver Apple MacBook USB-C charger in Science Auditorium",
            "hidden_details": {"scratches": "blue tape around cable end"},
            "time_start": (now - timedelta(hours=1)).isoformat(),
            "time_end": now.isoformat(),
            "location_name": "Science Auditorium",
            "latitude": 37.4261,
            "longitude": -122.1714,
        },
    )
    assert found.status_code == 200
    wf = found.json()["workflow"]
    assert wf["case_state"] == "Possible match"
    assert wf["auto_reported_to_owner"] is True
    assert wf["notified_owner_id"] == "owner-1"

    logs = client.get(f"/api/audit-logs?case_id={wf['case_id']}").json()
    assert any(l["action"] == "auto_reported_to_owner" for l in logs)
