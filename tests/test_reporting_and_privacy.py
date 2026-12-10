"""Tests for reporting, AI extraction/correction, PII redaction, and privacy guarantees."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from tests.conftest import make_test_image_b64


def test_ai_extraction_and_user_correction(test_client):
    client, _ = test_client
    now = datetime.now(timezone.utc)

    # 1. Preview AI extraction
    ext = client.post(
        "/api/reports/extract",
        json={
            "report_type": "lost",
            "description": "Black Sony wireless headphones with small sticker on left earcup",
        },
    )
    assert ext.status_code == 200
    data = ext.json()
    assert data["category"] == "headphones"
    assert data["colour"] == "black"
    assert data["brand"] == "Sony"
    assert any("sticker" in m for m in data["distinguishing_marks"])

    # 2. Submit report, then let user correct AI-extracted fields
    created = client.post(
        "/api/reports",
        json={
            "report_type": "lost",
            "reporter_id": "owner-1",
            "description": "Lost dark headset near library",
            "time_start": (now - timedelta(hours=3)).isoformat(),
            "time_end": (now - timedelta(hours=2)).isoformat(),
            "location_name": "Main Library",
            "latitude": 37.4275,
            "longitude": -122.1697,
        },
    )
    assert created.status_code == 200
    item_id = created.json()["item"]["id"]

    corrected = client.patch(
        f"/api/reports/{item_id}",
        headers={"X-User-Id": "owner-1", "X-User-Role": "owner"},
        json={
            "category": "headphones",
            "colour": "navy",
            "brand": "Bose",
            "distinguishing_marks": ["engraved initials ML"],
        },
    )
    assert corrected.status_code == 200
    item = corrected.json()["item"]
    assert item["user_corrected"] is True
    assert item["colour"] == "navy"
    assert item["brand"] == "Bose"
    assert "engraved initials ML" in item["distinguishing_marks"]


def test_pii_redaction_and_preverification_privacy_and_no_phone_leak(test_client):
    client, _ = test_client
    now = datetime.now(timezone.utc)

    # Finder submits an ID card with a photo -> automatic GaussianBlur PII redaction
    resp = client.post(
        "/api/reports",
        json={
            "report_type": "found",
            "reporter_id": "finder-1",
            "description": "Found blue student ID card with face photo and ID number",
            "hidden_details": {"serial_last4": "7391", "stickers": "red star on back"},
            "time_start": (now - timedelta(hours=1)).isoformat(),
            "time_end": now.isoformat(),
            "location_name": "Engineering Hall",
            "latitude": 37.4282,
            "longitude": -122.1731,
            "photo_base64": make_test_image_b64((37, 99, 235)),
        },
    )
    assert resp.status_code == 200
    finder_view = resp.json()["item"]
    assert finder_view["pii_redacted"] is True
    assert len(finder_view["redaction_notes"]) >= 1
    assert finder_view["contains_id"] is True
    assert finder_view["photo_url"] is not None  # Finder can see their own redacted upload

    # Claimant (owner-1) listing found reports MUST NOT see found photo or hidden details!
    owner_list = client.get("/api/reports?report_type=found", headers={"X-User-Id": "owner-1", "X-User-Role": "owner"})
    assert owner_list.status_code == 200
    found_for_owner = owner_list.json()[0]
    assert found_for_owner["photo_url"] is None
    assert found_for_owner["photo_masked"] is True
    assert found_for_owner["hidden_details"] == {}
    assert found_for_owner["hidden_details_masked"] is True

    # Ensure NO phone numbers appear anywhere in user/report/case responses
    users_text = client.get("/api/users").text
    reports_text = owner_list.text
    assert "+1-555-990" not in users_text
    assert "+1-555-990" not in reports_text


def test_analyze_uploaded_image_returns_text_message_and_redacted_preview(test_client):
    client, _ = test_client
    res = client.post(
        "/api/reports/analyze-image",
        json={
            "photo_base64": make_test_image_b64((25, 45, 190)),
            "description": "Blue student ID card",
            "report_type": "found",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert "Image analyzed" in body["message"]
    assert body["pii_redacted"] is True
    assert body["suggested_category"] == "id_card"
    assert body["redacted_preview_base64"].startswith("data:image/jpeg;base64,")
