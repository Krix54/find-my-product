"""Case state constants and LangGraph shared state definition."""

from __future__ import annotations

from enum import Enum
from typing import Any, TypedDict


class CaseState(str, Enum):
    OPEN = "Open"
    POSSIBLE_MATCH = "Possible match"
    VERIFYING = "Verifying"
    APPROVED = "Approved"
    PICKUP_SCHEDULED = "Pickup scheduled"
    RETURNED = "Returned"
    REJECTED = "Rejected"
    ESCALATED = "Escalated"


class CaseGraphState(TypedDict, total=False):
    action: str  # "new_report" | "start_verification" | "verify_answers" | "staff_approve" | "schedule_pickup" | "confirm_handover"
    item_id: str
    case_id: str
    actor_id: str
    actor_role: str
    intake_result: dict[str, Any]
    best_match: dict[str, Any] | None
    all_matches: list[dict[str, Any]]
    case_state: str
    requires_staff_approval: bool
    verification_questions: list[dict[str, str]]
    verification_result: dict[str, Any]
    notifications_sent: list[str]
    auto_reported_to_owner: bool
    notified_owner_id: str | None
    handover_info: dict[str, Any]
    trace: list[str]
