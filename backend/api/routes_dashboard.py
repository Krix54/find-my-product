"""Dashboard analytics and audit trail endpoints."""

from __future__ import annotations

from collections import Counter
from datetime import timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.agents.state import CaseState
from backend.db.models import AuditLog, Case, Item
from backend.db.session import get_db

router = APIRouter(prefix="/api", tags=["dashboard"])


def _as_utc(dt):
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


@router.get("/dashboard")
def get_dashboard_metrics(db: Session = Depends(get_db)):
    cases = db.query(Case).all()
    lost_items = db.query(Item).filter(Item.report_type == "lost").all()

    active_states = {
        CaseState.OPEN.value,
        CaseState.POSSIBLE_MATCH.value,
        CaseState.VERIFYING.value,
        CaseState.APPROVED.value,
        CaseState.PICKUP_SCHEDULED.value,
        CaseState.ESCALATED.value,
    }
    open_cases = sum(1 for c in cases if c.state in active_states)
    pending_approvals = sum(
        1
        for c in cases
        if c.state == CaseState.ESCALATED.value
        or (c.requires_staff_approval and not c.staff_approved and c.state not in {CaseState.RETURNED.value, CaseState.REJECTED.value})
    )
    returned_cases = [c for c in cases if c.state == CaseState.RETURNED.value]
    rejected_cases = [c for c in cases if c.state == CaseState.REJECTED.value]

    # Recovery rate across resolved/matched cases (or total cases if none resolved yet)
    total_cases = len(cases)
    recovery_rate = round((len(returned_cases) / total_cases) * 100.0, 1) if total_cases > 0 else 0.0

    durations_hours: list[float] = []
    for c in returned_cases:
        if c.returned_at and c.created_at:
            diff = (_as_utc(c.returned_at) - _as_utc(c.created_at)).total_seconds() / 3600.0
            durations_hours.append(max(0.1, diff))
    avg_return_time_hours = round(sum(durations_hours) / len(durations_hours), 2) if durations_hours else 0.0

    # Common loss locations
    loc_counts: Counter[str] = Counter()
    loc_coords: dict[str, tuple[float, float]] = {}
    for item in lost_items:
        loc_counts[item.location_name] += 1
        loc_coords[item.location_name] = (item.latitude, item.longitude)

    common_loss_locations = [
        {
            "location_name": loc,
            "count": cnt,
            "latitude": loc_coords[loc][0],
            "longitude": loc_coords[loc][1],
        }
        for loc, cnt in loc_counts.most_common(6)
    ]

    state_breakdown = dict(Counter(c.state for c in cases))

    return {
        "open_cases": open_cases,
        "pending_approvals": pending_approvals,
        "total_cases": total_cases,
        "returned_count": len(returned_cases),
        "rejected_count": len(rejected_cases),
        "recovery_rate_percent": recovery_rate,
        "avg_return_time_hours": avg_return_time_hours,
        "common_loss_locations": common_loss_locations,
        "state_breakdown": state_breakdown,
    }


@router.get("/audit-logs")
def list_audit_logs(case_id: str | None = None, limit: int = 80, db: Session = Depends(get_db)):
    q = db.query(AuditLog)
    if case_id:
        q = q.filter(AuditLog.case_id == case_id)
    logs = q.order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": a.id,
            "case_id": a.case_id,
            "actor_id": a.actor_id,
            "actor_role": a.actor_role,
            "action": a.action,
            "details": a.details,
            "created_at": a.created_at,
        }
        for a in logs
    ]
