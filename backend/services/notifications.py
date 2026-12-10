"""Notification service: dispatches persistent in-app alerts and email outbox records."""

from __future__ import annotations

from sqlalchemy.orm import Session

from backend.db.models import AuditLog, EmailOutbox, Notification, User


def dispatch_notification(
    db: Session,
    user: User,
    case_id: str | None,
    title: str,
    body: str,
    metadata: dict | None = None,
    send_email: bool = True,
) -> Notification:
    """Send in-app notification + email outbox entry without ever exposing phone numbers."""
    meta = dict(metadata or {})
    # Safety guard: strip any accidental phone fields
    meta.pop("phone", None)
    meta.pop("phone_private", None)

    notif = Notification(
        user_id=user.id,
        case_id=case_id,
        channel="in_app",
        title=title,
        body=body,
        metadata_json=meta,
    )
    db.add(notif)

    if send_email and user.email:
        email_row = EmailOutbox(
            recipient_email=user.email,
            case_id=case_id,
            subject=f"[FindBack] {title}",
            body=body,
            status="sent",
        )
        db.add(email_row)

    db.add(
        AuditLog(
            case_id=case_id,
            actor_id=user.id,
            actor_role="agent:notification",
            action="notification_dispatched",
            details={"channel": "in_app+email" if send_email else "in_app", "title": title},
        )
    )
    db.flush()
    return notif
