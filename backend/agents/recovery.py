"""5. Recovery Agent: schedules pickup, issues one-time QR + OTP, confirms handover, closes case."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from backend.agents.state import CaseState
from backend.db.models import AuditLog, Case, Handover, Item, User
from backend.services.qr_otp import (
    generate_otp_and_hash,
    generate_qr_token,
    render_qr_svg,
    verify_otp,
)


def schedule_pickup(
    db: Session,
    case: Case,
    actor_id: str,
    actor_role: str,
    pickup_location: str = "Main Campus Lost & Found Desk (Student Center Room 102)",
    window_start: datetime | None = None,
    window_end: datetime | None = None,
) -> Handover:
    if case.state not in {CaseState.APPROVED.value, CaseState.PICKUP_SCHEDULED.value}:
        raise ValueError(f"Cannot schedule pickup while case is in state '{case.state}'.")

    existing = db.query(Handover).filter(Handover.case_id == case.id).first()
    if existing:
        return existing

    now = datetime.now(timezone.utc)
    start = window_start or (now + timedelta(hours=1))
    end = window_end or (start + timedelta(hours=24))

    qr_token = generate_qr_token()
    otp_plain, otp_hash = generate_otp_and_hash()
    qr_svg = render_qr_svg(f"findback:{case.id}:{qr_token}")

    handover = Handover(
        case_id=case.id,
        pickup_location=pickup_location,
        pickup_window_start=start,
        pickup_window_end=end,
        qr_token=qr_token,
        qr_svg=qr_svg,
        otp_code_hash=otp_hash,
        otp_preview=otp_plain,
        used=False,
    )
    db.add(handover)
    case.state = CaseState.PICKUP_SCHEDULED.value
    trace = list(case.workflow_trace or [])
    trace.append("recovery_agent:pickup_scheduled_qr_otp_issued")
    case.workflow_trace = trace

    db.add(
        AuditLog(
            case_id=case.id,
            actor_id=actor_id,
            actor_role=actor_role,
            action="pickup_scheduled",
            details={"pickup_location": pickup_location, "qr_token_prefix": qr_token[:10]},
        )
    )
    db.flush()
    return handover


def confirm_handover(
    db: Session,
    case: Case,
    staff_user: User,
    qr_token: str | None = None,
    otp_code: str | None = None,
) -> Handover:
    if staff_user.role != "staff":
        raise PermissionError("Only Desk Staff can confirm final item handover.")
    if case.state != CaseState.PICKUP_SCHEDULED.value:
        raise ValueError(f"Case must be in 'Pickup scheduled' state (current: '{case.state}').")

    handover = db.query(Handover).filter(Handover.case_id == case.id).first()
    if not handover:
        raise ValueError("No handover ticket exists for this case.")
    if handover.used:
        raise ValueError("One-time QR/OTP has already been used.")

    qr_ok = bool(qr_token and qr_token.strip() == handover.qr_token)
    otp_ok = bool(otp_code and verify_otp(otp_code, handover.otp_code_hash))
    if not (qr_ok or otp_ok):
        db.add(
            AuditLog(
                case_id=case.id,
                actor_id=staff_user.id,
                actor_role=staff_user.role,
                action="handover_token_failed",
                details={"qr_supplied": bool(qr_token), "otp_supplied": bool(otp_code)},
            )
        )
        db.flush()
        raise ValueError("Invalid QR token or OTP code.")

    now = datetime.now(timezone.utc)
    handover.used = True
    handover.confirmed_by_staff_id = staff_user.id
    handover.confirmed_at = now

    case.state = CaseState.RETURNED.value
    case.returned_at = now
    trace = list(case.workflow_trace or [])
    trace.append("recovery_agent:handover_confirmed_case_returned")
    case.workflow_trace = trace

    for item_id in (case.lost_item_id, case.found_item_id):
        if item_id:
            item = db.get(Item, item_id)
            if item:
                item.status = "returned"

    db.add(
        AuditLog(
            case_id=case.id,
            actor_id=staff_user.id,
            actor_role=staff_user.role,
            action="handover_confirmed",
            details={"method": "qr" if qr_ok else "otp", "handover_id": handover.id},
        )
    )
    db.flush()
    return handover
