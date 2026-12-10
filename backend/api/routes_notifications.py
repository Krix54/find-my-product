"""Notification & email outbox endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.db.models import EmailOutbox, Notification
from backend.db.session import get_db

router = APIRouter(prefix="/api", tags=["notifications"])


@router.get("/notifications")
def list_notifications(user_id: str | None = None, db: Session = Depends(get_db)):
    q = db.query(Notification)
    if user_id:
        q = q.filter(Notification.user_id == user_id)
    rows = q.order_by(Notification.created_at.desc()).limit(100).all()
    return [
        {
            "id": n.id,
            "user_id": n.user_id,
            "case_id": n.case_id,
            "channel": n.channel,
            "title": n.title,
            "body": n.body,
            "is_read": n.is_read,
            "metadata": n.metadata_json,
            "created_at": n.created_at,
        }
        for n in rows
    ]


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(notif_id: str, db: Session = Depends(get_db)):
    notif = db.get(Notification, notif_id)
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notif.is_read = True
    db.commit()
    return {"id": notif.id, "is_read": True}


@router.get("/emails")
def list_email_outbox(recipient_email: str | None = None, db: Session = Depends(get_db)):
    q = db.query(EmailOutbox)
    if recipient_email:
        q = q.filter(EmailOutbox.recipient_email == recipient_email)
    rows = q.order_by(EmailOutbox.created_at.desc()).limit(100).all()
    return [
        {
            "id": e.id,
            "recipient_email": e.recipient_email,
            "case_id": e.case_id,
            "subject": e.subject,
            "body": e.body,
            "status": e.status,
            "created_at": e.created_at,
        }
        for e in rows
    ]
