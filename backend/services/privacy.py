"""Safety & Privacy controls: PII image redaction (GaussianBlur) and viewer-safe serialization."""

from __future__ import annotations

import io
import uuid
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter

from backend.config import settings


def redact_image_pii(
    image_bytes: bytes,
    category: str,
    description: str,
    custom_boxes: list[list[float]] | None = None,
) -> tuple[bytes, bool, list[str]]:
    """
    Blur ID numbers, card numbers, and faces on uploaded photos.
    Returns (redacted_jpeg_bytes, pii_redacted_flag, redaction_notes).
    """
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    w, h = img.size
    low = (description or "").lower()
    cat = (category or "").lower()

    boxes: list[tuple[float, float, float, float, str]] = []

    if custom_boxes:
        for b in custom_boxes:
            if len(b) == 4:
                boxes.append((float(b[0]), float(b[1]), float(b[2]), float(b[3]), "User-marked PII region"))

    # Automatic ID card / credit card / badge redaction zones
    if cat in settings.id_categories or cat == "wallet" or any(
        kw in low for kw in ("id card", "student id", "card", "license", "passport", "badge", "number", "ssn")
    ):
        # Portrait/face region (top-left/left-middle on standard IDs) + ID/card number band (lower half)
        boxes.append((0.06, 0.14, 0.36, 0.72, "Blurred face/portrait zone on ID/card"))
        boxes.append((0.35, 0.48, 0.94, 0.88, "Blurred ID/card number band"))

    # Face/person detection heuristic for photos mentioning people/selfie/wallpaper face
    if any(kw in low for kw in ("face", "portrait", "selfie", "person", "lockscreen")):
        boxes.append((0.25, 0.10, 0.75, 0.55, "Blurred face/lockscreen portrait region"))

    notes: list[str] = []
    if boxes:
        for x1f, y1f, x2f, y2f, note in boxes:
            x1 = max(0, min(w - 1, int(x1f * w)))
            y1 = max(0, min(h - 1, int(y1f * h)))
            x2 = max(x1 + 2, min(w, int(x2f * w)))
            y2 = max(y1 + 2, min(h, int(y2f * h)))
            crop = img.crop((x1, y1, x2, y2)).filter(ImageFilter.GaussianBlur(radius=18))
            img.paste(crop, (x1, y1))
            draw = ImageDraw.Draw(img)
            draw.rectangle([x1, y1, x2 - 1, y2 - 1], outline=(220, 38, 38), width=2)
            notes.append(note)

    out = io.BytesIO()
    img.save(out, format="JPEG", quality=90)
    return out.getvalue(), len(notes) > 0, notes


def save_item_photo(
    image_bytes: bytes,
    category: str,
    description: str,
    custom_boxes: list[list[float]] | None = None,
) -> tuple[str, str, bool, list[str]]:
    """Save redacted photo to storage; unredacted bytes are never exposed via public URLs."""
    file_id = uuid.uuid4().hex
    raw_path = settings.storage_dir / f"{file_id}_raw.jpg"
    redacted_path = settings.storage_dir / f"{file_id}_safe.jpg"

    raw_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    raw_img.save(raw_path, format="JPEG", quality=92)

    redacted_bytes, pii_redacted, notes = redact_image_pii(
        image_bytes, category=category, description=description, custom_boxes=custom_boxes
    )
    redacted_path.write_bytes(redacted_bytes)
    return str(raw_path), f"/uploads/{redacted_path.name}", pii_redacted, notes


def can_view_found_photo_and_secrets(
    viewer_role: str,
    viewer_id: str | None,
    item_reporter_id: str,
    case_state: str | None,
) -> bool:
    """
    Safety rule: Never show claimants the found item's photo or hidden details
    before verification is Approved (or Pickup scheduled / Returned).
    Staff and the original finder themselves can inspect their own submission.
    """
    if viewer_role == "staff":
        return True
    if viewer_id and viewer_id == item_reporter_id:
        return True
    return case_state in {"Approved", "Pickup scheduled", "Returned"}
