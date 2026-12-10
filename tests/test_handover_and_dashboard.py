"""Tests for Recovery Agent handover (QR/OTP), one-time replay guard, and Dashboard analytics."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from tests.conftest import make_test_image_b64


def test_handover_qr_otp_and_dashboard_metrics(test_client):
    client, _ = test_client
    now = datetime.now(timezone.utc)
    img = make_test_image_b64((16, 185, 129))

    # Standard non-high-value bottle auto-approves upon passing verification
    client.post(
        "/api/reports",
        json={
            "report_type": "found",
            "reporter_id": "finder-1",
            "description": "Found green Hydro Flask bottle near library",
            "hidden_details": {
                "stickers": "blue mountain decal on base",
                "scratches": "minor scrape near cap",
            },
            "time_start": (now - timedelta(hours=1)).isoformat(),
            "time_end": now.isoformat(),
            "location_name": "Main Library",
            "latitude": 37.4275,
            "longitude": -122.1697,
            "photo_base64": img,
        },
    )
    lost = client.post(
        "/api/reports",
        json={
            "report_type": "lost",
            "reporter_id": "owner-1",
            "description": "Lost green Hydro Flask bottle at library",
            "time_start": (now - timedelta(hours=3)).isoformat(),
            "time_end": (now - timedelta(hours=2)).isoformat(),
            "location_name": "Main Library",
            "latitude": 37.4276,
            "longitude": -122.1696,
            "photo_base64": img,
        },
    ).json()
    case_id = lost["workflow"]["case_id"]

    qs = client.post(
        f"/api/cases/{case_id}/verify/start",
        headers={"X-User-Id": "owner-1", "X-User-Role": "owner"},
    ).json()["questions"]
    ans = [{"id": q["id"], "answer": "blue mountain decal on base and scrape near cap"} for q in qs]
    ver = client.post(
        f"/api/cases/{case_id}/verify/submit",
        headers={"X-User-Role": "owner"},
        json={"claimant_id": "owner-1", "answers": ans},
    ).json()
    assert ver["case"]["state"] == "Approved"

    # Schedule pickup -> generates QR SVG & 6-digit OTP
    sched = client.post(
        f"/api/cases/{case_id}/handover/schedule",
        headers={"X-User-Role": "owner"},
        json={"actor_id": "owner-1", "pickup_location": "Student Union Desk"},
    )
    assert sched.status_code == 200
    handover = sched.json()["handover"]
    assert sched.json()["state"] == "Pickup scheduled"
    assert "<svg" in handover["qr_svg"]
    assert len(handover["otp_preview"]) == 6

    # Wrong OTP fails
    bad = client.post(
        f"/api/cases/{case_id}/handover/confirm",
        json={"staff_id": "staff-1", "otp_code": "000000"},
    )
    assert bad.status_code == 400

    # Staff confirms with valid OTP -> Returned
    ok = client.post(
        f"/api/cases/{case_id}/handover/confirm",
        json={"staff_id": "staff-1", "otp_code": handover["otp_preview"]},
    )
    assert ok.status_code == 200
    assert ok.json()["state"] == "Returned"
    assert ok.json()["handover"]["used"] is True

    # Replay attempt fails
    replay = client.post(
        f"/api/cases/{case_id}/handover/confirm",
        json={"staff_id": "staff-1", "otp_code": handover["otp_preview"]},
    )
    assert replay.status_code == 400

    # Dashboard metrics reflect the returned case and loss location
    dash = client.get("/api/dashboard").json()
    assert dash["total_cases"] == 1
    assert dash["returned_count"] == 1
    assert dash["open_cases"] == 0
    assert dash["recovery_rate_percent"] == 100.0
    assert dash["avg_return_time_hours"] > 0
    assert dash["common_loss_locations"][0]["location_name"] == "Main Library"
