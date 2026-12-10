"""LangGraph StateGraph orchestrator tracking every FindBack case end-to-end."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from backend.agents.matching import find_opposite_matches
from backend.agents.notification import run_notification_agent
from backend.agents.state import CaseGraphState, CaseState
from backend.agents.verification import compute_requires_staff_approval
from backend.db.models import AuditLog, Case, Item


def build_findback_graph(db: Session):
    """Compile a LangGraph StateGraph bound to the active DB session for a case workflow."""

    def intake_node(state: CaseGraphState) -> CaseGraphState:
        trace = list(state.get("trace") or [])
        trace.append("langgraph:intake_checked")
        return {"trace": trace}

    def matching_node(state: CaseGraphState) -> CaseGraphState:
        item = db.get(Item, state["item_id"])
        trace = list(state.get("trace") or [])
        if not item:
            trace.append("langgraph:item_missing")
            return {"all_matches": [], "best_match": None, "trace": trace}

        matches = find_opposite_matches(db, item, limit=5)
        best = matches[0] if matches else None
        trace.append(f"langgraph:matching_found_{len(matches)}")
        return {"all_matches": matches, "best_match": best, "trace": trace}

    def case_sync_node(state: CaseGraphState) -> CaseGraphState:
        item = db.get(Item, state["item_id"])
        best = state.get("best_match")
        trace = list(state.get("trace") or [])
        if not item:
            return {"trace": trace}

        if best:
            lost_item = db.get(Item, best["lost_item_id"])
            found_item = db.get(Item, best["found_item_id"])
            # Update existing open case for the lost item if one exists, else create a Case
            existing_case = (
                db.query(Case)
                .filter(
                    Case.lost_item_id == best["lost_item_id"],
                    Case.state.in_([CaseState.OPEN.value, CaseState.POSSIBLE_MATCH.value]),
                )
                .first()
            )
            if existing_case:
                case = existing_case
                case.found_item_id = best["found_item_id"]
                case.finder_id = found_item.reporter_id if found_item else None
            else:
                case = Case(
                    lost_item_id=best["lost_item_id"],
                    found_item_id=best["found_item_id"],
                    owner_id=lost_item.reporter_id if lost_item else None,
                    finder_id=found_item.reporter_id if found_item else None,
                )
                db.add(case)

            case.state = CaseState.POSSIBLE_MATCH.value
            case.match_score = best["match_score"]
            case.image_similarity = best["image_similarity"]
            case.text_similarity = best["text_similarity"]
            case.time_plausibility = best["time_plausibility"]
            case.distance_meters = best["distance_meters"]
            case.match_reasons = best["reasons"]
            case.requires_staff_approval = compute_requires_staff_approval(case, lost_item, found_item)
            trace.append("langgraph:case_possible_match")
            case.workflow_trace = trace
            db.flush()

            db.add(
                AuditLog(
                    case_id=case.id,
                    actor_id=item.reporter_id,
                    actor_role="agent:matching",
                    action="match_proposed",
                    details={"match_score": case.match_score, "reasons": case.match_reasons},
                )
            )
            db.flush()
            return {
                "case_id": case.id,
                "case_state": case.state,
                "requires_staff_approval": case.requires_staff_approval,
                "trace": trace,
            }

        # No match yet: ensure an Open tracking case exists for lost items
        if item.report_type == "lost":
            case = Case(
                lost_item_id=item.id,
                owner_id=item.reporter_id,
                state=CaseState.OPEN.value,
                workflow_trace=[*trace, "langgraph:case_open"],
            )
            db.add(case)
            db.flush()
            db.add(
                AuditLog(
                    case_id=case.id,
                    actor_id=item.reporter_id,
                    actor_role="agent:intake",
                    action="case_opened",
                    details={"lost_item_id": item.id},
                )
            )
            db.flush()
            return {"case_id": case.id, "case_state": case.state, "trace": case.workflow_trace}

        trace.append("langgraph:found_item_indexed_open")
        return {"case_state": CaseState.OPEN.value, "trace": trace}

    def notify_node(state: CaseGraphState) -> CaseGraphState:
        case_id = state.get("case_id")
        item = db.get(Item, state["item_id"])
        trace = list(state.get("trace") or [])
        sent: list[str] = []
        auto_reported = False
        notified_owner_id = None
        if case_id:
            case = db.get(Case, case_id)
            if case and case.state == CaseState.POSSIBLE_MATCH.value:
                sent = run_notification_agent(db, case, "possible_match")
                trace.append("langgraph:notified_possible_match")
                if item and item.report_type == "found" and case.owner_id:
                    auto_reported = True
                    notified_owner_id = case.owner_id
                    trace.append("langgraph:auto_reported_to_owner")
                    db.add(
                        AuditLog(
                            case_id=case.id,
                            actor_id=item.reporter_id,
                            actor_role="agent:notification",
                            action="auto_reported_to_owner",
                            details={
                                "found_item_id": item.id,
                                "owner_id": case.owner_id,
                                "match_score": case.match_score,
                            },
                        )
                    )
                case.workflow_trace = trace
                db.flush()
        return {
            "notifications_sent": sent,
            "auto_reported_to_owner": auto_reported,
            "notified_owner_id": notified_owner_id,
            "trace": trace,
        }

    graph = StateGraph(CaseGraphState)
    graph.add_node("intake", intake_node)
    graph.add_node("matching", matching_node)
    graph.add_node("case_sync", case_sync_node)
    graph.add_node("notify", notify_node)

    graph.add_edge(START, "intake")
    graph.add_edge("intake", "matching")
    graph.add_edge("matching", "case_sync")
    graph.add_edge("case_sync", "notify")
    graph.add_edge("notify", END)

    return graph.compile()


def orchestrate_new_report(db: Session, item: Item) -> dict[str, Any]:
    """Run the compiled LangGraph orchestrator whenever a new lost or found report is created or updated."""
    app = build_findback_graph(db)
    result = app.invoke(
        {
            "action": "new_report",
            "item_id": item.id,
            "actor_id": item.reporter_id,
            "actor_role": "owner" if item.report_type == "lost" else "finder",
            "trace": ["langgraph:start"],
        }
    )
    return dict(result)
