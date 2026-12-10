"""Tests for ownership verification, false-claim attempt blocking, and staff approval gates."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from tests.conftest import make_test_image_b64


def _setup_matched_case(client, *, description_lost: str, description_found: str, hidden_details: dict):
    now = datetime.now(timezone.utc)
    img = make_test_image_b64((25, 35, 60))

    client.post(
        "/api/reports",
        json={
            "report_type": "found",
            "reporter_id": "finder-1",
            "description": description_found,
            "hidden_details": hidden_details,
            "time_start": (now - timedelta(hours=1)).isoformat(),
            "time_end": now.isoformat(),
            "location_name": "Student Union",
            "latitude": 37.4241,
            "longitude": -122.1704,
            "photo_base64": img,
        },
    )
    lost = client.post(
        "/api/reports",
        json={
            "report_type": "lost",
            "reporter_id": "owner-1",
            "description": description_lost,
            "time_start": (now - timedelta(hours=3)).isoformat(),
            "time_end": (now - timedelta(hours=2)).isoformat(),
            "location_name": "Student Union",
            "latitude": 37.4242,
            "longitude": -122.1703,
            "photo_base64": img,
        },
    ).json()
    return lost["workflow"]["case_id"]


def test_false_claim_attempt_blocks_after_max_attempts_and_logs_audit(test_client):
    client, _ = test_client
    case_id = _setup_matched_case(
        client,
        description_lost="Lost my blue Hydro Flask water bottle",
        description_found="Found blue Hydro Flask water bottle",
        hidden_details={
            "stickers": "yellow Yosemite bear sticker on side",
            "scratches": "deep dent on bottom left rim",
        },
    )

    # Start verification -> generates 2-3 hidden-detail questions
    start = client.post(
        f"/api/cases/{case_id}/verify/start",
        headers={"X-User-Id": "owner-1", "X-User-Role": "owner"},
    )
    assert start.status_code == 200
    questions = start.json()["questions"]
    assert 2 <= len(questions) <= 3

    # Impostor makes 3 false-claim attempts with wrong guesses
    for attempt in range(1, 4):
        if attempt > 1:
            start = client.post(
                f"/api/cases/{case_id}/verify/start",
                headers={"X-User-Id": "owner-1", "X-User-Role": "owner"},
            )
            questions = start.json()["questions"]

        wrong_answers = [{"id": q["id"], "answer": "pink unicorn sticker and brand new no dents"} for q in questions]
        sub = client.post(
            f"/api/cases/{case_id}/verify/submit",
            headers={"X-User-Role": "owner"},
            json={"claimant_id": "owner-1", "answers": wrong_answers},
        )
        assert sub.status_code == 200
        body = sub.json()
        assert body["evaluation"]["passed"] is False
        # Found photo must STILL remain hidden!
        assert body["case"]["found_item"]["photo_url"] is None
        assert body["case"]["found_item"]["photo_masked"] is True

    # After 3rd failed attempt, case must be Rejected and locked
    assert body["case"]["state"] == "Rejected"
    assert body["attempts_remaining"] == 0

    # 4th attempt is blocked
    fourth = client.post(
        f"/api/cases/{case_id}/verify/start",
        headers={"X-User-Id": "owner-1", "X-User-Role": "owner"},
    )
    assert fourth.status_code == 400

    # Staff received alert & audit trail logged all failed attempts
    staff_notifs = client.get("/api/notifications?user_id=staff-1").json()
    assert any("Blocked false/failed claim" in n["title"] for n in staff_notifs)
    logs = client.get(f"/api/audit-logs?case_id={case_id}").json()
    assert sum(1 for l in logs if l["action"] == "verification_submitted") == 3


def test_high_value_item_requires_staff_approval_after_passing_verification(test_client):
    client, _ = test_client
    case_id = _setup_matched_case(
        client,
        description_lost="Lost black Sony headphones at Student Union",
        description_found="Found black Sony wireless headphones",
        hidden_details={
            "scratches": "small scuff on right earcup hinge",
            "case_detail": "navy carrying pouch with silver carabiner",
        },
    )

    start = client.post(
        f"/api/cases/{case_id}/verify/start",
        headers={"X-User-Id": "owner-1", "X-User-Role": "owner"},
    )
    questions = start.json()["questions"]

    correct_answers = []
    for q in questions:
        if q["field"] == "scratches":
            correct_answers.append({"id": q["id"], "answer": "scuff on right earcup hinge"})
        elif q["field"] == "case_detail":
            correct_answers.append({"id": q["id"], "answer": "navy pouch with silver carabiner"})
        else:
            correct_answers.append({"id": q["id"], "answer": "scuff on right earcup hinge inside navy pouch"})

    sub = client.post(
        f"/api/cases/{case_id}/verify/submit",
        headers={"X-User-Role": "owner"},
        json={"claimant_id": "owner-1", "answers": correct_answers},
    )
    assert sub.status_code == 200
    res = sub.json()
    assert res["evaluation"]["passed"] is True
    # Because headphones are high-value, case must escalate to Desk Staff instead of auto-approving!
    assert res["case"]["requires_staff_approval"] is True
    assert res["case"]["state"] == "Escalated"

    # Non-staff cannot approve
    forbidden = client.post(
        f"/api/cases/{case_id}/staff/review",
        json={"staff_id": "owner-1", "decision": "approve", "note": "self approve"},
    )
    assert forbidden.status_code == 403

    # Desk Staff approves -> Approved and photo unmasked for verified owner
    approved = client.post(
        f"/api/cases/{case_id}/staff/review",
        json={"staff_id": "staff-1", "decision": "approve", "note": "Verified receipt & marks"},
    )
    assert approved.status_code == 200
    assert approved.json()["state"] == "Approved"
