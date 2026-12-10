"""Case lifecycle endpoints: matching, verification Q&A, staff approvals, pickup QR/OTP, handover."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from backend.agents.matching import find_opposite_matches, score_item_pair
from backend.agents.notification import run_notification_agent
from backend.agents.recovery import confirm_handover, schedule_pickup
from backend.agents.state import CaseState
from backend.agents.verification import (
    compute_requires_staff_approval,
    start_verification_session,
    submit_verification_answers,
)
from backend.api.routes_reports import serialize_item
from backend.api.schemas import (
    HandoverConfirmIn,
    HandoverScheduleIn,
    StaffReviewIn,
    VerificationSubmitIn,
)
from backend.db.models import AuditLog, Case, Handover, Item, User, VerificationSession
from backend.db.session import get_db

router = APIRouter(prefix="/api/cases", tags=["cases"])


def serialize_case(
    db: Session,
    case: Case,
    viewer_role: str = "owner",
    viewer_id: str | None = None,
) -> dict:
    lost_item = db.get(Item, case.lost_item_id) if case.lost_item_id else None
    found_item = db.get(Item, case.found_item_id) if case.found_item_id else None

    sessions = (
        db.query(VerificationSession)
        .filter(VerificationSession.case_id == case.id)
        .order_by(VerificationSession.attempt_number.asc())
        .all()
    )
    handover = db.query(Handover).filter(Handover.case_id == case.id).first()

    # Never leak private user phone numbers! Only names/roles.
    owner = db.get(User, case.owner_id) if case.owner_id else None
    finder = db.get(User, case.finder_id) if case.finder_id else None

    handover_payload = None
    if handover:
        show_secret_otp = viewer_role == "staff" or (viewer_id and viewer_id == case.owner_id)
        handover_payload = {
            "id": handover.id,
            "pickup_location": handover.pickup_location,
            "pickup_window_start": handover.pickup_window_start,
            "pickup_window_end": handover.pickup_window_end,
            "qr_token": handover.qr_token if show_secret_otp else None,
            "qr_svg": handover.qr_svg if show_secret_otp else None,
            "otp_preview": handover.otp_preview if show_secret_otp else "******",
            "used": handover.used,
            "confirmed_at": handover.confirmed_at,
        }

    return {
        "id": case.id,
        "state": case.state,
        "owner_id": case.owner_id,
        "owner_name": owner.name if owner else None,
        "finder_id": case.finder_id,
        "finder_name": finder.name if finder else None,
        "match_score": case.match_score,
        "image_similarity": case.image_similarity,
        "text_similarity": case.text_similarity,
        "time_plausibility": case.time_plausibility,
        "distance_meters": case.distance_meters,
        "match_reasons": case.match_reasons,
        "requires_staff_approval": case.requires_staff_approval,
        "staff_approved": case.staff_approved,
        "staff_decision_note": case.staff_decision_note,
        "attempt_count": case.attempt_count,
        "max_attempts": case.max_attempts,
        "workflow_trace": case.workflow_trace,
        "lost_item": (
            serialize_item(db, lost_item, viewer_role=viewer_role, viewer_id=viewer_id, case_state=case.state)
            if lost_item
            else None
        ),
        "found_item": (
            serialize_item(db, found_item, viewer_role=viewer_role, viewer_id=viewer_id, case_state=case.state)
            if found_item
            else None
        ),
        "verification_sessions": [
            {
                "id": s.id,
                "attempt_number": s.attempt_number,
                "questions": s.questions,
                "answers": s.answers,
                "score": s.score,
                "passed": s.passed,
                "evaluation": s.evaluation if (viewer_role == "staff" or s.answers) else {},
                "created_at": s.created_at,
            }
            for s in sessions
        ],
        "handover": handover_payload,
        "created_at": case.created_at,
        "updated_at": case.updated_at,
        "returned_at": case.returned_at,
    }


@router.get("")
def list_cases(
    state: str | None = None,
    x_user_id: str | None = Header(default=None),
    x_user_role: str = Header(default="owner"),
    db: Session = Depends(get_db),
):
    q = db.query(Case)
    if state:
        q = q.filter(Case.state == state)
    cases = q.order_by(Case.updated_at.desc()).all()
    return [serialize_case(db, c, viewer_role=x_user_role, viewer_id=x_user_id) for c in cases]


@router.get("/{case_id}")
def get_case(
    case_id: str,
    x_user_id: str | None = Header(default=None),
    x_user_role: str = Header(default="owner"),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    return serialize_case(db, case, viewer_role=x_user_role, viewer_id=x_user_id)


@router.get("/{case_id}/matches")
def get_case_matches(case_id: str, db: Session = Depends(get_db)):
    case = db.get(Case, case_id)
    if not case or not case.lost_item_id:
        raise HTTPException(status_code=404, detail="Case or lost item not found.")
    lost_item = db.get(Item, case.lost_item_id)
    if not lost_item:
        raise HTTPException(status_code=404, detail="Lost item not found.")
    return {"case_id": case.id, "matches": find_opposite_matches(db, lost_item, limit=5)}


@router.post("/{case_id}/link/{found_item_id}")
def link_found_item(
    case_id: str,
    found_item_id: str,
    x_user_id: str | None = Header(default=None),
    x_user_role: str = Header(default="staff"),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    found_item = db.get(Item, found_item_id)
    if not case or not found_item or not case.lost_item_id:
        raise HTTPException(status_code=404, detail="Case or found item not found.")
    lost_item = db.get(Item, case.lost_item_id)
    scored = score_item_pair(lost_item, found_item)
    case.found_item_id = found_item.id
    case.finder_id = found_item.reporter_id
    case.state = CaseState.POSSIBLE_MATCH.value
    case.match_score = scored["match_score"]
    case.image_similarity = scored["image_similarity"]
    case.text_similarity = scored["text_similarity"]
    case.time_plausibility = scored["time_plausibility"]
    case.distance_meters = scored["distance_meters"]
    case.match_reasons = scored["reasons"]
    case.requires_staff_approval = compute_requires_staff_approval(case, lost_item, found_item)
    db.add(
        AuditLog(
            case_id=case.id,
            actor_id=x_user_id,
            actor_role=x_user_role,
            action="manual_match_linked",
            details={"found_item_id": found_item.id, "match_score": case.match_score},
        )
    )
    run_notification_agent(db, case, "possible_match")
    db.commit()
    return serialize_case(db, case, viewer_role=x_user_role, viewer_id=x_user_id)


@router.post("/{case_id}/verify/start")
def start_case_verification(
    case_id: str,
    x_user_id: str | None = Header(default=None),
    x_user_role: str = Header(default="owner"),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    try:
        session = start_verification_session(db, case, actor_id=x_user_id or (case.owner_id or "system"), actor_role=x_user_role)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    run_notification_agent(db, case, "verification_started")
    db.commit()
    return {
        "case": serialize_case(db, case, viewer_role=x_user_role, viewer_id=x_user_id),
        "session_id": session.id,
        "questions": session.questions,
    }


@router.post("/{case_id}/verify/submit")
def submit_case_verification(
    case_id: str,
    payload: VerificationSubmitIn,
    x_user_role: str = Header(default="owner"),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    try:
        session, eval_res = submit_verification_answers(
            db,
            case,
            actor_id=payload.claimant_id,
            actor_role=x_user_role,
            answers=[a.model_dump() for a in payload.answers],
        )
    except ValueError as exc:
        db.commit()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if case.state == CaseState.APPROVED.value:
        run_notification_agent(db, case, "approved")
    elif case.state == CaseState.ESCALATED.value:
        run_notification_agent(db, case, "escalated")
    elif case.state == CaseState.REJECTED.value:
        run_notification_agent(db, case, "rejected")

    db.commit()
    return {
        "case": serialize_case(db, case, viewer_role=x_user_role, viewer_id=payload.claimant_id),
        "evaluation": eval_res,
        "attempt_number": session.attempt_number,
        "attempts_remaining": max(0, case.max_attempts - case.attempt_count),
    }


@router.post("/{case_id}/staff/review")
def staff_review_case(case_id: str, payload: StaffReviewIn, db: Session = Depends(get_db)):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    staff = db.get(User, payload.staff_id)
    if not staff or staff.role != "staff":
        raise HTTPException(status_code=403, detail="Only Desk Staff can perform staff approvals.")

    case.staff_reviewer_id = staff.id
    case.staff_decision_note = payload.note.strip()
    trace = list(case.workflow_trace or [])

    if payload.decision == "approve":
        case.staff_approved = True
        case.state = CaseState.APPROVED.value
        trace.append("staff_review:approved")
        run_notification_agent(db, case, "approved")
    else:
        case.staff_approved = False
        case.state = CaseState.REJECTED.value
        trace.append("staff_review:rejected")
        run_notification_agent(db, case, "rejected")

    case.workflow_trace = trace
    db.add(
        AuditLog(
            case_id=case.id,
            actor_id=staff.id,
            actor_role="staff",
            action=f"staff_{payload.decision}",
            details={"note": case.staff_decision_note, "new_state": case.state},
        )
    )
    db.commit()
    return serialize_case(db, case, viewer_role="staff", viewer_id=staff.id)


@router.post("/{case_id}/handover/schedule")
def schedule_case_handover(
    case_id: str,
    payload: HandoverScheduleIn,
    x_user_role: str = Header(default="owner"),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    try:
        schedule_pickup(
            db,
            case,
            actor_id=payload.actor_id,
            actor_role=x_user_role,
            pickup_location=payload.pickup_location,
            window_start=payload.pickup_window_start,
            window_end=payload.pickup_window_end,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    run_notification_agent(db, case, "pickup_scheduled")
    db.commit()
    return serialize_case(db, case, viewer_role=x_user_role, viewer_id=payload.actor_id)


@router.post("/{case_id}/handover/confirm")
def confirm_case_handover(case_id: str, payload: HandoverConfirmIn, db: Session = Depends(get_db)):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    staff = db.get(User, payload.staff_id)
    if not staff:
        raise HTTPException(status_code=404, detail="Staff user not found.")

    try:
        confirm_handover(
            db,
            case,
            staff_user=staff,
            qr_token=payload.qr_token,
            otp_code=payload.otp_code,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        db.commit()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    run_notification_agent(db, case, "returned")
    db.commit()
    return serialize_case(db, case, viewer_role="staff", viewer_id=staff.id)
