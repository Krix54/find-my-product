"""1. Intake Agent: cleans report text, extracts structured attributes, asks for missing details."""

from __future__ import annotations

import re
from typing import Any

from backend.services.llm_extractor import extract_item_attributes


def run_intake_agent(
    report_type: str,
    description: str,
    category: str | None = None,
    colour: str | None = None,
    brand: str | None = None,
    distinguishing_marks: list[str] | None = None,
    hidden_details: dict[str, Any] | None = None,
    has_photo: bool = False,
) -> dict[str, Any]:
    cleaned_desc = re.sub(r"\s+", " ", (description or "")).strip()
    extracted = extract_item_attributes(
        cleaned_desc,
        provided_category=category,
        provided_colour=colour,
        provided_brand=brand,
    )

    merged_marks = list(dict.fromkeys([*(distinguishing_marks or []), *extracted["distinguishing_marks"]]))

    missing_prompts: list[str] = []
    if not extracted["colour"]:
        missing_prompts.append("What is the primary colour of the item?")
    if not extracted["brand"] and extracted["category"] not in {"keys", "id_card", "other"}:
        missing_prompts.append("Do you recall the brand or model name?")
    if not merged_marks:
        missing_prompts.append("Are there any stickers, scratches, engravings, or unique marks?")
    if report_type == "found" and not hidden_details:
        missing_prompts.append(
            "Please record 1–2 private details (e.g., contents, lockscreen wallpaper, inner tag) for ownership verification."
        )
    if report_type == "found" and not has_photo:
        missing_prompts.append("Uploading a photo of the found item improves visual matching accuracy.")

    return {
        "cleaned_description": cleaned_desc,
        "category": extracted["category"],
        "colour": extracted["colour"],
        "brand": extracted["brand"],
        "distinguishing_marks": merged_marks,
        "is_high_value": extracted["is_high_value"],
        "contains_id": extracted["contains_id"],
        "intake_questions": missing_prompts,
        "ai_extracted": extracted,
    }
