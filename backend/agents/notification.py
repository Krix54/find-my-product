"""4. Notification Agent: triggers role-appropriate in-app + email alerts without sharing phone numbers."""

from __future__ import annotations

from sqlalchemy.orm import Session

from backend.agents.state import CaseState
from backend.db.models import Case, User
from backend.services.notifications import dispatch_notification


def run_notification_agent(db: Session, case: Case, event: str) -> list[str]:
    sent: list[str] = []
    owner = db.get(User, case.owner_id) if case.owner_id else None
    finder = db.get(User, case.finder_id) if case.finder_id else None
    staff_users = db.query(User).filter(User.role == "staff").all()

    if event == "possible_match" and owner:
        dispatch_notification(
            db,
            owner,
            case.id,
            title="Possible match found for your lost item",
            body=(
                f"FindBack found a potential match (confidence {case.match_score:.0%}). "
                "Complete ownership verification questions to proceed. "
                "Found item photos remain hidden until ownership is verified."
            ),
            metadata={"state": case.state, "match_score": case.match_score},
        )
        sent.append(f"owner:{owner.id}:possible_match")

    elif event == "verification_started" and owner:
        dispatch_notification(
            db,
            owner,
            case.id,
            title="Ownership verification ready",
            body="Please answer 2–3 quick questions about non-public details of your item.",
            metadata={"state": case.state},
        )
        sent.append(f"owner:{owner.id}:verification_started")

    elif event == "approved" and owner:
        dispatch_notification(
            db,
            owner,
            case.id,
            title="Ownership verified — schedule pickup",
            body="Your ownership verification succeeded! You can now schedule a desk pickup to receive your QR & OTP.",
            metadata={"state": case.state},
        )
        sent.append(f"owner:{owner.id}:approved")

    elif event == "escalated":
        for staff in staff_users:
            dispatch_notification(
                db,
                staff,
                case.id,
                title=f"Staff review required (Case {case.id[:8]})",
                body=(
                    f"Case {case.id[:8]} entered '{case.state}' "
                    "(high-value item, ID document, low-confidence match, or doubtful verification)."
                ),
                metadata={"state": case.state, "match_score": case.match_score},
            )
            sent.append(f"staff:{staff.id}:escalated")
        if owner:
            dispatch_notification(
                db,
                owner,
                case.id,
                title="Case sent to desk staff for review",
                body="Your claim is under Desk Staff review for safety verification.",
                metadata={"state": case.state},
            )
            sent.append(f"owner:{owner.id}:escalated")

    elif event == "rejected":
        if owner:
            dispatch_notification(
                db,
                owner,
                case.id,
                title="Claim rejected after verification check",
                body="Ownership verification did not match the item's private details.",
                metadata={"state": case.state},
            )
            sent.append(f"owner:{owner.id}:rejected")
        for staff in staff_users:
            dispatch_notification(
                db,
                staff,
                case.id,
                title=f"Blocked false/failed claim (Case {case.id[:8]})",
                body=f"Case {case.id[:8]} was rejected after {case.attempt_count} failed verification attempts.",
                metadata={"state": case.state},
            )
            sent.append(f"staff:{staff.id}:rejected")

    elif event == "pickup_scheduled":
        if owner:
            dispatch_notification(
                db,
                owner,
                case.id,
                title="Pickup scheduled — QR & OTP issued",
                body="Your pickup slot is confirmed. Present your one-time QR code or 6-digit OTP at the Lost & Found desk.",
                metadata={"state": case.state},
            )
            sent.append(f"owner:{owner.id}:pickup_scheduled")
        if finder:
            dispatch_notification(
                db,
                finder,
                case.id,
                title="Found item matched & pickup scheduled",
                body="Thank you! The verified owner has scheduled pickup at the Lost & Found desk.",
                metadata={"state": case.state},
            )
            sent.append(f"finder:{finder.id}:pickup_scheduled")

    elif event == "returned":
        for recipient, label in ((owner, "owner"), (finder, "finder")):
            if recipient:
                dispatch_notification(
                    db,
                    recipient,
                    case.id,
                    title="Item returned & case closed",
                    body="Handover confirmed by desk staff. Thank you for using FindBack!",
                    metadata={"state": CaseState.RETURNED.value},
                )
                sent.append(f"{label}:{recipient.id}:returned")

    db.flush()
    return sent
