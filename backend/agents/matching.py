"""2. Matching Agent: multimodal scoring (CLIP image + text embedding + time + Haversine geo distance)."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from backend.config import settings
from backend.db.models import Item
from backend.db.session import cosine_similarity


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 1)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_time_plausibility(lost_start: datetime, lost_end: datetime, found_start: datetime, found_end: datetime) -> tuple[float, str]:
    ls, le = _as_utc(lost_start), _as_utc(lost_end)
    fs, fe = _as_utc(found_start), _as_utc(found_end)

    # Overlap between lost and found windows
    if fe >= ls and fs <= le:
        return 1.0, "Time plausible: found window overlaps reported loss window."

    # Found after loss window ended
    if fs >= le:
        hours_after = (fs - le).total_seconds() / 3600.0
        if hours_after <= 6:
            return 0.95, f"Time plausible: found {hours_after:.1f}h after loss window."
        if hours_after <= 48:
            return 0.80, f"Time plausible: found {hours_after:.1f}h after loss window."
        if hours_after <= 168:
            return 0.58, f"Time possible: found {hours_after / 24:.1f} days after loss."
        return 0.30, f"Time weak: found {hours_after / 24:.1f} days after loss."

    # Found BEFORE the item was supposedly lost -> implausible unless small clock skew
    hours_before = (ls - fe).total_seconds() / 3600.0
    if hours_before <= 1.0:
        return 0.65, f"Minor time skew ({hours_before * 60:.0f}m before loss window)."
    return 0.12, f"Time implausible: found {hours_before:.1f}h before reported loss."


def score_item_pair(lost: Item, found: Item) -> dict[str, Any]:
    text_sim = cosine_similarity(lost.text_embedding, found.text_embedding)

    has_both_images = bool(lost.clip_embedding and found.clip_embedding)
    img_sim = cosine_similarity(lost.clip_embedding, found.clip_embedding) if has_both_images else 0.0

    time_score, time_note = compute_time_plausibility(
        lost.time_start, lost.time_end, found.time_start, found.time_end
    )

    dist_m = haversine_meters(lost.latitude, lost.longitude, found.latitude, found.longitude)
    if dist_m <= 50:
        geo_score = 1.0
    elif dist_m <= 250:
        geo_score = 0.88
    elif dist_m <= 800:
        geo_score = 0.70
    elif dist_m <= 2500:
        geo_score = 0.45
    else:
        geo_score = 0.15

    # Structured attribute alignment bonus
    attr_bonus = 0.0
    reasons: list[str] = []
    if lost.category == found.category:
        attr_bonus += 0.12
        reasons.append(f"Category match: {lost.category}")
    elif lost.category != "other" and found.category != "other":
        attr_bonus -= 0.15
        reasons.append(f"Category mismatch ({lost.category} vs {found.category})")

    if lost.colour and found.colour and lost.colour.lower() == found.colour.lower():
        attr_bonus += 0.06
        reasons.append(f"Colour match: {lost.colour}")

    if lost.brand and found.brand and lost.brand.lower() == found.brand.lower():
        attr_bonus += 0.08
        reasons.append(f"Brand match: {lost.brand}")

    if has_both_images:
        composite = (
            0.34 * img_sim
            + 0.34 * text_sim
            + 0.16 * time_score
            + 0.16 * geo_score
            + attr_bonus
        )
        reasons.append(f"Image similarity (CLIP): {img_sim:.2f}")
    else:
        composite = (
            0.52 * text_sim
            + 0.24 * time_score
            + 0.24 * geo_score
            + attr_bonus
        )
        reasons.append("Text-first match (owner did not upload a photo)")

    composite = round(max(0.0, min(1.0, composite)), 3)
    reasons.append(f"Text similarity: {text_sim:.2f}")
    reasons.append(time_note)
    reasons.append(f"Location distance: {dist_m:.0f}m ({lost.location_name} <-> {found.location_name})")

    return {
        "lost_item_id": lost.id,
        "found_item_id": found.id,
        "match_score": composite,
        "image_similarity": round(img_sim, 3),
        "text_similarity": round(text_sim, 3),
        "time_plausibility": round(time_score, 3),
        "distance_meters": dist_m,
        "reasons": reasons,
    }


def find_opposite_matches(db: Session, source_item: Item, limit: int = 5) -> list[dict[str, Any]]:
    """Compare a new report against open reports of the opposite type."""
    opposite_type = "found" if source_item.report_type == "lost" else "lost"
    candidates = (
        db.query(Item)
        .filter(Item.report_type == opposite_type, Item.status == "open")
        .all()
    )

    scored: list[dict[str, Any]] = []
    for cand in candidates:
        lost_item = source_item if source_item.report_type == "lost" else cand
        found_item = cand if source_item.report_type == "lost" else source_item
        result = score_item_pair(lost_item, found_item)
        if result["match_score"] >= settings.min_match_threshold:
            scored.append(result)

    scored.sort(key=lambda x: x["match_score"], reverse=True)
    return scored[:limit]
