"""Tests for category grouping (vehicle, household, electronics, etc.) and bottom chatbot privacy."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from tests.conftest import make_test_image_b64


def test_products_by_category_and_chatbot_privacy(test_client):
    client, _ = test_client
    now = datetime.now(timezone.utc)

    # Seed one vehicle, one household, and one electronics (with hidden secret & photo)
    client.post(
        "/api/reports",
        json={
            "report_type": "lost",
            "reporter_id": "owner-1",
            "description": "Red bicycle helmet near Stadium Gate B",
            "time_start": (now - timedelta(hours=2)).isoformat(),
            "time_end": (now - timedelta(hours=1)).isoformat(),
            "location_name": "Campus Stadium Gate B",
            "latitude": 37.4345,
            "longitude": -122.1610,
        },
    )
    client.post(
        "/api/reports",
        json={
            "report_type": "found",
            "reporter_id": "finder-1",
            "description": "Black compact umbrella and steel lunchbox found at cafe",
            "hidden_details": {"contents": "secret blue band"},
            "time_start": (now - timedelta(hours=1)).isoformat(),
            "time_end": now.isoformat(),
            "location_name": "Student Union Cafe",
            "latitude": 37.4241,
            "longitude": -122.1704,
            "photo_base64": make_test_image_b64((30, 30, 30)),
        },
    )
    client.post(
        "/api/reports",
        json={
            "report_type": "found",
            "reporter_id": "finder-1",
            "description": "Silver Apple MacBook laptop found at Library",
            "hidden_details": {"wallpaper": "golden gate bridge sunset"},
            "time_start": (now - timedelta(hours=1)).isoformat(),
            "time_end": now.isoformat(),
            "location_name": "Main Library",
            "latitude": 37.4275,
            "longitude": -122.1697,
            "photo_base64": make_test_image_b64((180, 180, 190)),
        },
    )

    grouped = client.get(
        "/api/products/by-category",
        headers={"X-User-Id": "owner-1", "X-User-Role": "owner"},
    )
    assert grouped.status_code == 200
    groups_by_key = {g["key"]: g for g in grouped.json()["groups"]}
    assert groups_by_key["vehicle"]["count"] == 1
    assert groups_by_key["household"]["count"] == 1
    assert groups_by_key["electronics"]["count"] == 1

    # Chatbot query for electronics MUST return the laptop but mask photo & hidden_details
    chat_elec = client.post(
        "/api/chatbot",
        headers={"X-User-Id": "owner-1", "X-User-Role": "owner"},
        json={"message": "Show electronics"},
    )
    assert chat_elec.status_code == 200
    elec_body = chat_elec.json()
    assert len(elec_body["matched_items"]) == 1
    assert elec_body["matched_items"][0]["photo_url"] is None
    assert elec_body["matched_items"][0]["photo_masked"] is True
    assert "golden gate bridge sunset" not in chat_elec.text
    assert "+1-555-990" not in chat_elec.text

    # Chatbot query for vehicle items
    chat_veh = client.post(
        "/api/chatbot",
        headers={"X-User-Id": "owner-1", "X-User-Role": "owner"},
        json={"message": "Show vehical items"},
    )
    assert chat_veh.status_code == 200
    assert len(chat_veh.json()["matched_items"]) == 1
    assert chat_veh.json()["matched_items"][0]["category_group"] == "vehicle"

    # Chatbot query for household items
    chat_hh = client.post(
        "/api/chatbot",
        headers={"X-User-Id": "owner-1", "X-User-Role": "owner"},
        json={"message": "Any household items?"},
    )
    assert chat_hh.status_code == 200
    assert len(chat_hh.json()["matched_items"]) == 1
    assert chat_hh.json()["matched_items"][0]["category_group"] == "household"
