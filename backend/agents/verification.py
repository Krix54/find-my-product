"""3. Verification Agent: asks 2-3 hidden-detail questions, enforces attempt limits & safety gates."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from backend.agents.state import CaseState
from backend.config import settings
from backend.db.models import AuditLog, Case, Item, VerificationSession
from backend.services.llm_extractor import (
    evaluate_verification_answers,
    generate_verification_questions,
)


def compute_requires_staff_approval(case: Case, lost_item: Item | None, found_item: Item | None) -> bool:
    high_val = bool(
        (lost_item and (lost_item.is_high_value or lost_item.contains_id))
        or (found_item and (found_item.is_high_value or found_item.contains_id))
    )
    low_conf = case.match_score < settings.low_confidence_threshold
    return high_val or low_conf


def start_verification_session(db: Session, case: Case, actor_id: str, actor_role: str) -> VerificationSession:
    if case.attempt_count >= case.max_attempts:
        raise ValueError("Maximum verification attempts reached for this case.")

    found_item = db.get(Item, case.found_item_id) if case.found_item_id else None
    lost_item = db.get(Item, case.lost_item_id) if case.lost_item_id else None
    if not found_item:
        raise ValueError("No matched found item linked to this case.")

    found_dict = {
        "category": found_item.category,
        "description": found_item.description,
        "hidden_details": found_item.hidden_details,
        "distinguishing_marks": found_item.distinguishing_marks,
    }
    lost_dict = {
        "category": lost_item.category if lost_item else "",
        "description": lost_item.description if lost_item else "",
    }
    questions = generate_verification_questions(found_dict, lost_dict)

    session = VerificationSession(
        case_id=case.id,
        attempt_number=case.attempt_count + 1,
        questions=questions,
        answers=[],
        evaluation={},
        score=0.0,
        passed=False,
    )
    db.add(session)
    case.state = CaseState.VERIFYING.value
    case.requires_staff_approval = compute_requires_staff_approval(case, lost_item, found_item)
    trace = list(case.workflow_trace or [])
    trace.append(f"verification_agent:generated_{len(questions)}_questions")
    case.workflow_trace = trace

    db.add(
        AuditLog(
            case_id=case.id,
            actor_id=actor_id,
            actor_role=actor_role,
            action="verification_started",
            details={"attempt_number": session.attempt_number, "question_count": len(questions)},
        )
    )
    db.flush()
    return session


def submit_verification_answers(
    db: Session,
    case: Case,
    actor_id: str,
    actor_role: str,
    answers: list[dict[str, str]],
) -> tuple[VerificationSession, dict[str, Any]]:
    if case.state in {CaseState.REJECTED.value, CaseState.RETURNED.value}:
        raise ValueError(f"Case is already closed in state '{case.state}'.")
    if case.attempt_count >= case.max_attempts:
        case.state = CaseState.REJECTED.value
        raise ValueError("Claim attempt limit exceeded; case rejected.")

    latest_session = (
        db.query(VerificationSession)
        .filter(VerificationSession.case_id == case.id)
        .order_by(VerificationSession.attempt_number.desc())
        .first()
    )
    if not latest_session or latest_session.answers:
        latest_session = start_verification_session(db, case, actor_id, actor_role)

    found_item = db.get(Item, case.found_item_id) if case.found_item_id else None
    lost_item = db.get(Item, case.lost_item_id) if case.lost_item_id else None
    if not found_item:
        raise ValueError("Matched found item not found.")

    found_dict = {
        "category": found_item.category,
        "description": found_item.description,
        "hidden_details": found_item.hidden_details,
        "distinguishing_marks": found_item.distinguishing_marks,
    }

    eval_res = evaluate_verification_answers(latest_session.questions, answers, found_dict)
    latest_session.answers = answers
    latest_session.evaluation = eval_res
    latest_session.score = float(eval_res["score"])
    latest_session.passed = bool(eval_res["passed"])

    case.attempt_count += 1
    case.requires_staff_approval = compute_requires_staff_approval(case, lost_item, found_item)
    trace = list(case.workflow_trace or [])

    if eval_res["passed"]:
        if case.requires_staff_approval and not case.staff_approved:
            case.state = CaseState.ESCALATED.value
            trace.append("verification_agent:passed_needs_staff_approval")
        else:
            case.state = CaseState.APPROVED.value
            trace.append("verification_agent:approved")
    elif eval_res.get("doubtful") and case.attempt_count >= case.max_attempts:
        case.state = CaseState.ESCALATED.value
        trace.append("verification_agent:doubtful_escalated")
    else:
        if case.attempt_count >= case.max_attempts:
            case.state = CaseState.REJECTED.value
            trace.append("verification_agent:max_attempts_rejected")
        else:
            # Stay in Verifying for remaining attempts
            case.state = CaseState.VERIFYING.value
            trace.append(f"verification_agent:attempt_{case.attempt_count}_failed")

    case.workflow_trace = trace
    db.add(
        AuditLog(
            case_id=case.id,
            actor_id=actor_id,
            actor_role=actor_role,
            action="verification_submitted",
            details={
                "attempt_number": case.attempt_count,
                "score": latest_session.score,
                "passed": latest_session.passed,
                "new_state": case.state,
            },
        )
    )
    db.flush()
    return latest_session, eval_res
