"""Products-by-category endpoint and privacy-safe AI Chatbot with live product data access."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.api.routes_reports import serialize_item
from backend.db.models import Case, Item
from backend.db.session import get_db
from backend.services.llm_extractor import (
    CATEGORY_GROUP_LABELS,
    get_category_group,
)

router = APIRouter(prefix="/api", tags=["chatbot-products"])


class ChatbotQueryIn(BaseModel):
    message: str = Field(..., min_length=1)
    category_filter: str | None = None


def _group_products(
    db: Session,
    viewer_role: str,
    viewer_id: str | None,
) -> dict[str, Any]:
    items = db.query(Item).order_by(Item.created_at.desc()).all()
    groups: dict[str, list[dict[str, Any]]] = {k: [] for k in CATEGORY_GROUP_LABELS}

    for it in items:
        case_state = None
        if it.report_type == "found":
            linked = (
                db.query(Case)
                .filter(Case.found_item_id == it.id)
                .order_by(Case.updated_at.desc())
                .first()
            )
            case_state = linked.state if linked else None
        serialized = serialize_item(
            db, it, viewer_role=viewer_role, viewer_id=viewer_id, case_state=case_state
        ).model_dump(mode="json")
        grp = get_category_group(it.category)
        serialized["category_group"] = grp
        serialized["category_group_label"] = CATEGORY_GROUP_LABELS[grp]
        groups[grp].append(serialized)

    return {
        "groups": [
            {
                "key": key,
                "label": label,
                "count": len(groups[key]),
                "items": groups[key],
            }
            for key, label in CATEGORY_GROUP_LABELS.items()
        ],
        "total_items": len(items),
    }


@router.get("/products/by-category")
def list_products_by_category(
    x_user_id: str | None = Header(default=None),
    x_user_role: str = Header(default="owner"),
    db: Session = Depends(get_db),
):
    return _group_products(db, viewer_role=x_user_role, viewer_id=x_user_id)


@router.post("/chatbot")
def query_chatbot(
    payload: ChatbotQueryIn,
    x_user_id: str | None = Header(default=None),
    x_user_role: str = Header(default="owner"),
    db: Session = Depends(get_db),
):
    grouped = _group_products(db, viewer_role=x_user_role, viewer_id=x_user_id)
    all_items: list[dict[str, Any]] = []
    for g in grouped["groups"]:
        all_items.extend(g["items"])

    q = payload.message.lower().strip()
    requested_group = payload.category_filter

    if not requested_group:
        if any(w in q for w in ("vehicle", "vehical", "bike", "bicycle", "scooter", "car", "helmet", "key")):
            requested_group = "vehicle"
        elif any(w in q for w in ("household", "bottle", "umbrella", "mug", "lunchbox", "home", "thermos")):
            requested_group = "household"
        elif any(w in q for w in ("electronic", "electronics", "laptop", "phone", "headphone", "charger", "watch", "sony", "apple")):
            requested_group = "electronics"
        elif any(w in q for w in ("document", "id card", "student id", "wallet", "passport", "license")):
            requested_group = "documents"
        elif any(w in q for w in ("bag", "backpack", "glasses", "accessory", "accessories")):
            requested_group = "accessories"

    # Check if user asks for summary/overview across all categories
    if any(w in q for w in ("all", "summary", "overview", "categories", "category", "list", "inventory")) and not requested_group:
        summary_lines = [
            f"• **{g['label']}**: {g['count']} item(s)" for g in grouped["groups"]
        ]
        return {
            "reply": (
                f"Here is the live product breakdown across {grouped['total_items']} reported items "
                "(hidden details & pre-verification found photos remain protected):\n"
                + "\n".join(summary_lines)
            ),
            "matched_items": all_items[:6],
            "category_counts": {g["key"]: g["count"] for g in grouped["groups"]},
        }

    # Filter by requested group or keyword search
    candidates = all_items
    if requested_group and requested_group in CATEGORY_GROUP_LABELS:
        candidates = [it for it in all_items if it["category_group"] == requested_group]

    tokens = [
        t
        for t in re.findall(r"[a-z0-9]+", q)
        if len(t) > 2
        and t
        not in {
            "show",
            "find",
            "list",
            "what",
            "where",
            "the",
            "are",
            "there",
            "any",
            "items",
            "item",
            "products",
            "product",
            "lost",
            "found",
            "vehicle",
            "vehical",
            "household",
            "electronics",
            "electronic",
            "documents",
            "accessories",
        }
    ]

    if tokens:
        scored = []
        for it in candidates:
            hay = f"{it['description']} {it['category']} {it['colour']} {it['brand']} {it['location_name']}".lower()
            hits = sum(1 for t in tokens if t in hay)
            if hits > 0:
                scored.append((hits, it))
        if scored:
            scored.sort(key=lambda x: x[0], reverse=True)
            candidates = [it for _, it in scored]

    if not candidates:
        return {
            "reply": "No matching products were found for that query. Try asking for 'electronics', 'vehicle', 'household', 'documents', or 'all categories'.",
            "matched_items": [],
            "category_counts": {g["key"]: g["count"] for g in grouped["groups"]},
        }

    group_title = CATEGORY_GROUP_LABELS.get(requested_group, "Matching Products")
    lines = [
        f"• [{it['report_type'].upper()}] {it['colour']} {it['brand']} {it['category']} — {it['location_name']} ({it['status']})".replace("  ", " ")
        for it in candidates[:5]
    ]
    return {
        "reply": f"**{group_title}** ({len(candidates)} found):\n" + "\n".join(lines),
        "matched_items": candidates[:5],
        "category_counts": {g["key"]: g["count"] for g in grouped["groups"]},
    }
