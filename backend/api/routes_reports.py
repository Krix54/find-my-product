"""Reporting endpoints: AI extraction preview, lost/found submission, photo PII redaction, and corrections."""

from __future__ import annotations

import base64
import io
import json
from datetime import datetime
from typing import Any

import numpy as np
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from PIL import Image
from sqlalchemy.orm import Session

from backend.agents.intake import run_intake_agent
from backend.agents.workflow import orchestrate_new_report
from backend.api.schemas import (
    ExtractPreviewIn,
    ExtractPreviewOut,
    ImageAnalyzeIn,
    ImageAnalyzeOut,
    ItemPublicOut,
    PublicUserOut,
    ReportCorrectionIn,
    ReportCreateIn,
)
from backend.db.models import AuditLog, Case, Item, User
from backend.db.session import get_db
from backend.services.embeddings import build_item_embedding_text, embed_image, embed_text
from backend.services.privacy import can_view_found_photo_and_secrets, redact_image_pii, save_item_photo

router = APIRouter(prefix="/api", tags=["reports"])


def serialize_item(
    db: Session,
    item: Item,
    viewer_role: str = "owner",
    viewer_id: str | None = None,
    case_state: str | None = None,
) -> ItemPublicOut:
    reporter = db.get(User, item.reporter_id)
    reporter_name = reporter.name if reporter else "Community Member"

    if item.report_type == "found":
        can_view = can_view_found_photo_and_secrets(
            viewer_role=viewer_role,
            viewer_id=viewer_id,
            item_reporter_id=item.reporter_id,
            case_state=case_state,
        )
    else:
        can_view = True

    photo_url = item.redacted_photo_path if can_view else None
    photo_masked = bool(item.redacted_photo_path and not can_view)
    hidden = item.hidden_details if can_view else {}
    hidden_masked = bool(item.hidden_details and not can_view)
    # Also avoid leaking specific private marks on found items before verification
    marks = item.distinguishing_marks if can_view else []

    return ItemPublicOut(
        id=item.id,
        report_type=item.report_type,
        reporter_id=item.reporter_id,
        reporter_name=reporter_name,
        status=item.status,
        description=item.description,
        category=item.category,
        colour=item.colour,
        brand=item.brand,
        distinguishing_marks=marks,
        hidden_details=hidden,
        hidden_details_masked=hidden_masked,
        user_corrected=item.user_corrected,
        intake_questions=item.intake_questions,
        photo_url=photo_url,
        photo_masked=photo_masked,
        pii_redacted=item.pii_redacted,
        redaction_notes=item.redaction_notes,
        is_high_value=item.is_high_value,
        contains_id=item.contains_id,
        time_start=item.time_start,
        time_end=item.time_end,
        location_name=item.location_name,
        latitude=item.latitude,
        longitude=item.longitude,
        created_at=item.created_at,
    )


@router.get("/users", response_model=list[PublicUserOut])
def list_users(db: Session = Depends(get_db)):
    users = db.query(User).order_by(User.role, User.name).all()
    return [PublicUserOut(id=u.id, name=u.name, email=u.email, role=u.role) for u in users]


@router.post("/reports/extract", response_model=ExtractPreviewOut)
def preview_extraction(payload: ExtractPreviewIn):
    intake = run_intake_agent(
        report_type=payload.report_type,
        description=payload.description,
        category=payload.category,
        colour=payload.colour,
        brand=payload.brand,
        distinguishing_marks=payload.distinguishing_marks,
        hidden_details=payload.hidden_details,
        has_photo=False,
    )
    return ExtractPreviewOut(
        cleaned_description=intake["cleaned_description"],
        category=intake["category"],
        colour=intake["colour"],
        brand=intake["brand"],
        distinguishing_marks=intake["distinguishing_marks"],
        is_high_value=intake["is_high_value"],
        contains_id=intake["contains_id"],
        intake_questions=intake["intake_questions"],
    )


def _infer_dominant_colour(image_bytes: bytes) -> tuple[str, int, int]:
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    w, h = img.size
    small = img.resize((32, 32))
    arr = np.asarray(small, dtype=np.float32).reshape(-1, 3)
    # Focus on center region so background affects colour less
    center = np.asarray(img.resize((32, 32)), dtype=np.float32)[8:24, 8:24, :].reshape(-1, 3)
    r, g, b = center.mean(axis=0) if len(center) else arr.mean(axis=0)
    mx, mn = max(r, g, b), min(r, g, b)
    if mx < 65:
        col = "black"
    elif mn > 205:
        col = "white"
    elif mx - mn < 24:
        col = "grey"
    elif r >= g and r >= b:
        col = "red" if r - g > 35 else "brown"
    elif g >= r and g >= b:
        col = "green"
    else:
        col = "blue"
    return col, w, h


@router.post("/reports/analyze-image", response_model=ImageAnalyzeOut)
def analyze_uploaded_image(payload: ImageAnalyzeIn):
    try:
        b64 = payload.photo_base64.split(",")[-1]
        image_bytes = base64.b64decode(b64)
        dom_colour, w, h = _infer_dominant_colour(image_bytes)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image data: {exc}") from exc

    intake = run_intake_agent(
        report_type=payload.report_type,
        description=payload.description or f"{dom_colour} item photo",
        colour=dom_colour,
        has_photo=True,
    )
    redacted_bytes, pii_redacted, notes = redact_image_pii(
        image_bytes,
        category=intake["category"],
        description=payload.description,
    )
    redacted_b64 = "data:image/jpeg;base64," + base64.b64encode(redacted_bytes).decode("ascii")

    cat_label = intake["category"] if intake["category"] != "other" else "item"
    brand_part = f"{intake['brand']} " if intake["brand"] else ""
    pii_msg = (
        f" Privacy protection applied ({'; '.join(notes)})."
        if pii_redacted
        else " No sensitive ID/face regions detected."
    )
    msg = (
        f"Image analyzed ({w}×{h}px): detected dominant colour '{dom_colour}' "
        f"for {brand_part}{cat_label}.{pii_msg} Ready to submit & match via CLIP."
    )

    return ImageAnalyzeOut(
        message=msg,
        dominant_colour=intake["colour"] or dom_colour,
        width=w,
        height=h,
        pii_redacted=pii_redacted,
        redaction_notes=notes,
        suggested_category=intake["category"],
        suggested_brand=intake["brand"],
        distinguishing_marks=intake["distinguishing_marks"],
        redacted_preview_base64=redacted_b64,
    )


def _create_report_internal(
    db: Session,
    *,
    report_type: str,
    reporter_id: str,
    description: str,
    category: str | None,
    colour: str | None,
    brand: str | None,
    distinguishing_marks: list[str],
    hidden_details: dict[str, Any],
    time_start: datetime,
    time_end: datetime,
    location_name: str,
    latitude: float,
    longitude: float,
    image_bytes: bytes | None,
    redaction_boxes: list[list[float]] | None,
) -> dict[str, Any]:
    reporter = db.get(User, reporter_id)
    if not reporter:
        raise HTTPException(status_code=404, detail="Reporter user not found.")

    intake = run_intake_agent(
        report_type=report_type,
        description=description,
        category=category,
        colour=colour,
        brand=brand,
        distinguishing_marks=distinguishing_marks,
        hidden_details=hidden_details,
        has_photo=bool(image_bytes),
    )

    raw_path = None
    redacted_url = None
    pii_redacted = False
    redaction_notes: list[str] = []
    clip_vec = None

    if image_bytes:
        raw_path, redacted_url, pii_redacted, redaction_notes = save_item_photo(
            image_bytes,
            category=intake["category"],
            description=intake["cleaned_description"],
            custom_boxes=redaction_boxes,
        )
        # Embed the redacted image so vectors stay consistent with stored asset
        clip_vec = embed_image(image_bytes)

    emb_text = build_item_embedding_text(
        intake["cleaned_description"],
        intake["category"],
        intake["colour"],
        intake["brand"],
        intake["distinguishing_marks"],
        location_name,
    )
    text_vec = embed_text(emb_text)

    item = Item(
        report_type=report_type,
        reporter_id=reporter_id,
        status="open",
        description=intake["cleaned_description"],
        category=intake["category"],
        colour=intake["colour"],
        brand=intake["brand"],
        distinguishing_marks=intake["distinguishing_marks"],
        hidden_details=hidden_details or {},
        ai_extracted=intake["ai_extracted"],
        user_corrected=bool(category or colour or brand),
        intake_questions=intake["intake_questions"],
        photo_path=raw_path,
        redacted_photo_path=redacted_url,
        pii_redacted=pii_redacted,
        redaction_notes=redaction_notes,
        is_high_value=intake["is_high_value"],
        contains_id=intake["contains_id"],
        time_start=time_start,
        time_end=time_end,
        location_name=location_name,
        latitude=latitude,
        longitude=longitude,
        clip_embedding=clip_vec,
        text_embedding=text_vec,
    )
    db.add(item)
    db.flush()

    db.add(
        AuditLog(
            case_id=None,
            actor_id=reporter_id,
            actor_role=reporter.role,
            action=f"{report_type}_report_created",
            details={
                "item_id": item.id,
                "category": item.category,
                "pii_redacted": pii_redacted,
                "has_photo": bool(image_bytes),
            },
        )
    )
    db.flush()

    workflow_result = orchestrate_new_report(db, item)
    db.commit()
    db.refresh(item)

    return {
        "item": serialize_item(db, item, viewer_role=reporter.role, viewer_id=reporter.id),
        "workflow": workflow_result,
    }


@router.post("/reports")
def create_report_json(payload: ReportCreateIn, db: Session = Depends(get_db)):
    image_bytes = None
    if payload.photo_base64:
        b64 = payload.photo_base64.split(",")[-1]
        image_bytes = base64.b64decode(b64)
    return _create_report_internal(
        db,
        report_type=payload.report_type,
        reporter_id=payload.reporter_id,
        description=payload.description,
        category=payload.category,
        colour=payload.colour,
        brand=payload.brand,
        distinguishing_marks=payload.distinguishing_marks,
        hidden_details=payload.hidden_details,
        time_start=payload.time_start,
        time_end=payload.time_end,
        location_name=payload.location_name,
        latitude=payload.latitude,
        longitude=payload.longitude,
        image_bytes=image_bytes,
        redaction_boxes=payload.redaction_boxes,
    )


@router.post("/reports/upload")
async def create_report_multipart(
    report_type: str = Form(...),
    reporter_id: str = Form(...),
    description: str = Form(...),
    time_start: datetime = Form(...),
    time_end: datetime = Form(...),
    location_name: str = Form(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
    category: str | None = Form(None),
    colour: str | None = Form(None),
    brand: str | None = Form(None),
    distinguishing_marks: str = Form("[]"),
    hidden_details: str = Form("{}"),
    photo: UploadFile | None = File(None),
    db: Session = Depends(get_db),
):
    image_bytes = await photo.read() if photo else None
    marks_list = json.loads(distinguishing_marks) if distinguishing_marks else []
    hidden_dict = json.loads(hidden_details) if hidden_details else {}
    return _create_report_internal(
        db,
        report_type=report_type,
        reporter_id=reporter_id,
        description=description,
        category=category,
        colour=colour,
        brand=brand,
        distinguishing_marks=marks_list,
        hidden_details=hidden_dict,
        time_start=time_start,
        time_end=time_end,
        location_name=location_name,
        latitude=latitude,
        longitude=longitude,
        image_bytes=image_bytes,
        redaction_boxes=None,
    )


@router.patch("/reports/{item_id}")
def correct_report(
    item_id: str,
    payload: ReportCorrectionIn,
    x_user_id: str | None = Header(default=None),
    x_user_role: str = Header(default="owner"),
    db: Session = Depends(get_db),
):
    item = db.get(Item, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Report not found.")

    if payload.description is not None:
        item.description = payload.description.strip()
    if payload.category is not None:
        item.category = payload.category.strip().lower()
    if payload.colour is not None:
        item.colour = payload.colour.strip().lower()
    if payload.brand is not None:
        item.brand = payload.brand.strip()
    if payload.distinguishing_marks is not None:
        item.distinguishing_marks = payload.distinguishing_marks

    item.user_corrected = True
    emb_text = build_item_embedding_text(
        item.description,
        item.category,
        item.colour,
        item.brand,
        item.distinguishing_marks,
        item.location_name,
    )
    item.text_embedding = embed_text(emb_text)

    db.add(
        AuditLog(
            case_id=None,
            actor_id=x_user_id or item.reporter_id,
            actor_role=x_user_role,
            action="report_user_corrected",
            details={
                "item_id": item.id,
                "category": item.category,
                "colour": item.colour,
                "brand": item.brand,
            },
        )
    )
    db.flush()
    workflow_result = orchestrate_new_report(db, item)
    db.commit()
    db.refresh(item)
    return {
        "item": serialize_item(db, item, viewer_role=x_user_role, viewer_id=x_user_id or item.reporter_id),
        "workflow": workflow_result,
    }


@router.get("/reports", response_model=list[ItemPublicOut])
def list_reports(
    report_type: str | None = None,
    x_user_id: str | None = Header(default=None),
    x_user_role: str = Header(default="owner"),
    db: Session = Depends(get_db),
):
    q = db.query(Item)
    if report_type in {"lost", "found"}:
        q = q.filter(Item.report_type == report_type)
    items = q.order_by(Item.created_at.desc()).all()

    out: list[ItemPublicOut] = []
    for it in items:
        case_state = None
        if it.report_type == "found":
            linked_case = (
                db.query(Case)
                .filter(Case.found_item_id == it.id)
                .order_by(Case.updated_at.desc())
                .first()
            )
            case_state = linked_case.state if linked_case else None
        out.append(serialize_item(db, it, viewer_role=x_user_role, viewer_id=x_user_id, case_state=case_state))
    return out
