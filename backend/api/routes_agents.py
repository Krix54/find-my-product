"""Direct AI Agents Hub API: inspect LangGraph topology, agent status, and invoke any of the 5 agents."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.agents.intake import run_intake_agent
from backend.agents.matching import find_opposite_matches
from backend.agents.notification import run_notification_agent
from backend.agents.recovery import schedule_pickup
from backend.agents.verification import start_verification_session
from backend.agents.workflow import orchestrate_new_report
from backend.config import settings
from backend.db.models import AuditLog, Case, Item
from backend.db.session import get_db

router = APIRouter(prefix="/api/agents", tags=["agents"])


class AgentInvokeIn(BaseModel):
    agent: Literal["intake", "matching", "verification", "notification", "recovery", "orchestrator"]
    item_id: str | None = None
    case_id: str | None = None
    description: str | None = None
    report_type: Literal["lost", "found"] = "lost"
    event: str = "possible_match"
    pickup_location: str = "Main Campus Lost & Found Desk (Student Center Room 102)"
    actor_id: str = "user-staff-elena"
    actor_role: str = "staff"


@router.get("/roster")
def get_agents_roster(db: Session = Depends(get_db)) -> dict[str, Any]:
    total_cases = db.query(Case).count()
    total_items = db.query(Item).count()
    total_logs = db.query(AuditLog).count()

    agents = [
        {
            "id": "intake",
            "step": 1,
            "name": "Intake Agent",
            "role": "Report Normalization & Attribute Extraction",
            "description": "Cleans raw descriptions, extracts category, colour, brand, and distinguishing marks, flags high-value/ID items, and prompts for missing details.",
            "provider": settings.llm_provider,
            "status": "online",
            "invocations": total_items,
            "inputs": ["description", "report_type", "photo (optional)"],
            "outputs": ["category", "colour", "brand", "distinguishing_marks", "intake_questions"],
        },
        {
            "id": "matching",
            "step": 2,
            "name": "Matching Agent",
            "role": "Multimodal Vector & Spatiotemporal Scoring",
            "description": "Compares each report against open opposite-type submissions using 512-d CLIP image similarity, 384-d text similarity, time plausibility, and Haversine distance.",
            "provider": f"clip:{settings.clip_provider} + text:{settings.text_provider}",
            "status": "online",
            "invocations": total_cases,
            "inputs": ["clip_embedding (512-d)", "text_embedding (384-d)", "time_window", "lat/lng"],
            "outputs": ["match_score", "image_similarity", "text_similarity", "time_plausibility", "distance_meters", "reasons"],
        },
        {
            "id": "verification",
            "step": 3,
            "name": "Verification Agent",
            "role": "Private Ownership Challenge & Fraud Guard",
            "description": "Generates 2–3 non-public questions (contents, scratches, wallpaper, stickers), grades answers, enforces 3-attempt limits, and escalates high-value/ID claims.",
            "provider": settings.llm_provider,
            "status": "online",
            "invocations": db.query(AuditLog).filter(AuditLog.action == "verification_started").count(),
            "inputs": ["hidden_details", "claimant_answers"],
            "outputs": ["questions", "score", "passed", "escalation_flag"],
        },
        {
            "id": "notification",
            "step": 4,
            "name": "Notification Agent",
            "role": "Privacy-Safe Multi-Channel Alerts",
            "description": "Dispatches in-app inbox notifications and email alerts to owners, finders, and desk staff without ever sharing phone numbers.",
            "provider": "in_app + email_outbox",
            "status": "online",
            "invocations": db.query(AuditLog).filter(AuditLog.action == "notification_dispatched").count(),
            "inputs": ["case_id", "event"],
            "outputs": ["in_app_notifications", "email_outbox_entries"],
        },
        {
            "id": "recovery",
            "step": 5,
            "name": "Recovery Agent",
            "role": "Pickup Scheduling & QR/OTP Handover",
            "description": "Schedules desk pickup windows, generates one-time QR SVGs and 6-digit OTPs, and closes cases as Returned upon staff confirmation.",
            "provider": "qr_svg + sha256_otp",
            "status": "online",
            "invocations": db.query(AuditLog).filter(AuditLog.action == "pickup_scheduled").count(),
            "inputs": ["approved_case_id", "pickup_location"],
            "outputs": ["qr_token", "qr_svg", "otp_preview", "returned_state"],
        },
    ]

    topology = {
        "nodes": ["START", "intake", "matching", "case_sync", "notify", "verification", "recovery", "END"],
        "edges": [
            ["START", "intake"],
            ["intake", "matching"],
            ["matching", "case_sync"],
            ["case_sync", "notify"],
            ["notify", "verification"],
            ["verification", "recovery"],
            ["recovery", "END"],
        ],
        "engine": "LangGraph StateGraph",
    }

    return {
        "agents": agents,
        "topology": topology,
        "stats": {"total_cases": total_cases, "total_items": total_items, "audit_events": total_logs},
    }


@router.post("/invoke")
def invoke_agent(payload: AgentInvokeIn, db: Session = Depends(get_db)) -> dict[str, Any]:
    if payload.agent == "intake":
        desc = payload.description
        rtype = payload.report_type
        if payload.item_id and not desc:
            item = db.get(Item, payload.item_id)
            if not item:
                raise HTTPException(status_code=404, detail="Item not found.")
            desc = item.description
            rtype = item.report_type
        if not desc or len(desc.strip()) < 3:
            raise HTTPException(status_code=400, detail="Provide a description or item_id for Intake Agent.")
        result = run_intake_agent(report_type=rtype, description=desc)
        return {"agent": "intake", "status": "completed", "result": result}

    if payload.agent == "matching":
        item = None
        if payload.item_id:
            item = db.get(Item, payload.item_id)
        elif payload.case_id:
            case = db.get(Case, payload.case_id)
            if case and case.lost_item_id:
                item = db.get(Item, case.lost_item_id)
        if not item:
            raise HTTPException(status_code=404, detail="Select a valid item or case to run Matching Agent.")
        matches = find_opposite_matches(db, item, limit=5)
        return {
            "agent": "matching",
            "status": "completed",
            "source_item": {"id": item.id, "report_type": item.report_type, "description": item.description},
            "result": {"match_count": len(matches), "matches": matches},
        }

    if payload.agent == "orchestrator":
        item = db.get(Item, payload.item_id) if payload.item_id else None
        if not item and payload.case_id:
            case = db.get(Case, payload.case_id)
            if case and case.lost_item_id:
                item = db.get(Item, case.lost_item_id)
        if not item:
            raise HTTPException(status_code=404, detail="Select a valid item or case to run LangGraph Orchestrator.")
        wf = orchestrate_new_report(db, item)
        db.commit()
        return {"agent": "orchestrator", "status": "completed", "result": wf}

    if payload.agent == "verification":
        if not payload.case_id:
            raise HTTPException(status_code=400, detail="case_id is required for Verification Agent.")
        case = db.get(Case, payload.case_id)
        if not case:
            raise HTTPException(status_code=404, detail="Case not found.")
        try:
            session = start_verification_session(db, case, actor_id=payload.actor_id, actor_role=payload.actor_role)
            db.commit()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "agent": "verification",
            "status": "completed",
            "result": {"case_id": case.id, "state": case.state, "questions": session.questions},
        }

    if payload.agent == "notification":
        if not payload.case_id:
            raise HTTPException(status_code=400, detail="case_id is required for Notification Agent.")
        case = db.get(Case, payload.case_id)
        if not case:
            raise HTTPException(status_code=404, detail="Case not found.")
        sent = run_notification_agent(db, case, payload.event)
        db.commit()
        return {"agent": "notification", "status": "completed", "result": {"dispatched": sent}}

    if payload.agent == "recovery":
        if not payload.case_id:
            raise HTTPException(status_code=400, detail="case_id is required for Recovery Agent.")
        case = db.get(Case, payload.case_id)
        if not case:
            raise HTTPException(status_code=404, detail="Case not found.")
        try:
            handover = schedule_pickup(
                db,
                case,
                actor_id=payload.actor_id,
                actor_role=payload.actor_role,
                pickup_location=payload.pickup_location,
            )
            db.commit()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "agent": "recovery",
            "status": "completed",
            "result": {
                "case_id": case.id,
                "state": case.state,
                "pickup_location": handover.pickup_location,
                "qr_token": handover.qr_token,
                "otp_preview": handover.otp_preview,
            },
        }

    raise HTTPException(status_code=400, detail="Unknown agent.")
