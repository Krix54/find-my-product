"""LLM extraction, verification question generation, and semantic answer grading."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from backend.config import settings

CATEGORIES: dict[str, tuple[str, ...]] = {
    "vehicle": ("bicycle", "bike", "scooter", "e-bike", "motorcycle", "helmet", "car key", "key fob", "skateboard"),
    "household": ("bottle", "hydroflask", "tumbler", "thermos", "flask", "umbrella", "lunchbox", "mug", "blanket", "pillow", "kettle", "tupperware"),
    "laptop": ("laptop", "macbook", "thinkpad", "xps", "notebook", "chromebook"),
    "phone": ("phone", "iphone", "galaxy", "pixel", "smartphone", "oneplus"),
    "headphones": ("headphones", "airpods", "earbuds", "earphones", "sony wh", "bose"),
    "charger": ("charger", "powerbank", "power bank", "adapter", "cable"),
    "watch": ("watch", "smartwatch", "apple watch", "garmin"),
    "wallet": ("wallet", "purse", "cardholder", "billfold"),
    "id_card": ("id card", "student id", "badge", "passport", "license", "aadhaar", "campus card"),
    "backpack": ("backpack", "bag", "rucksack", "satchel", "tote"),
    "keys": ("key", "keys", "keychain", "lanyard"),
    "bottle": ("bottle", "hydroflask", "tumbler", "thermos", "flask"),
    "glasses": ("glasses", "sunglasses", "spectacles", "ray-ban"),
}

CATEGORY_GROUP_MAP: dict[str, str] = {
    "vehicle": "vehicle",
    "keys": "vehicle",
    "household": "household",
    "bottle": "household",
    "laptop": "electronics",
    "phone": "electronics",
    "headphones": "electronics",
    "charger": "electronics",
    "watch": "electronics",
    "tablet": "electronics",
    "camera": "electronics",
    "id_card": "documents",
    "passport": "documents",
    "driver_license": "documents",
    "badge": "documents",
    "wallet": "documents",
    "backpack": "accessories",
    "glasses": "accessories",
    "jewelry": "accessories",
    "other": "etc",
}

CATEGORY_GROUP_LABELS: dict[str, str] = {
    "vehicle": "Vehicles & Mobility",
    "household": "Household Items",
    "electronics": "Electronics",
    "documents": "Documents & IDs",
    "accessories": "Bags & Accessories",
    "etc": "Other / Misc",
}


def get_category_group(category: str | None) -> str:
    return CATEGORY_GROUP_MAP.get((category or "other").lower().strip(), "etc")

COLOURS = (
    "black",
    "white",
    "silver",
    "grey",
    "gray",
    "space gray",
    "blue",
    "navy",
    "red",
    "crimson",
    "green",
    "olive",
    "yellow",
    "gold",
    "rose gold",
    "pink",
    "purple",
    "orange",
    "brown",
    "tan",
    "beige",
    "clear",
)

BRANDS = (
    "Apple",
    "Sony",
    "Samsung",
    "Dell",
    "Lenovo",
    "HP",
    "Asus",
    "Bose",
    "JBL",
    "Anker",
    "Hydro Flask",
    "Yeti",
    "Nike",
    "Herschel",
    "Fjallraven",
    "Ray-Ban",
    "Logitech",
    "Fossil",
    "Garmin",
    "Coach",
)


def _call_external_llm(system_prompt: str, user_prompt: str) -> dict[str, Any] | None:
    """Optional OpenAI or Gemini JSON call; returns None if offline/unconfigured."""
    try:
        if settings.llm_provider == "openai" and settings.openai_api_key:  # pragma: no cover
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={
                    "model": "gpt-4o-mini",
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.1,
                },
                timeout=12.0,
            )
            resp.raise_for_status()
            return json.loads(resp.json()["choices"][0]["message"]["content"])

        if settings.llm_provider == "gemini" and settings.gemini_api_key:  # pragma: no cover
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-2.0-flash:generateContent?key={settings.gemini_api_key}"
            )
            resp = httpx.post(
                url,
                json={
                    "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}],
                    "generationConfig": {"responseMimeType": "application/json"},
                },
                timeout=12.0,
            )
            resp.raise_for_status()
            text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text)
    except Exception:
        return None
    return None


def extract_item_attributes(
    description: str,
    provided_category: str | None = None,
    provided_colour: str | None = None,
    provided_brand: str | None = None,
) -> dict[str, Any]:
    """Extract category, colour, brand, distinguishing marks, and risk flags."""
    ext = _call_external_llm(
        "Extract lost/found item JSON with keys: category, colour, brand, "
        "distinguishing_marks (list[str]), is_high_value (bool), contains_id (bool).",
        f"Description: {description}\nProvided category: {provided_category or ''}",
    )
    if ext and isinstance(ext, dict) and "category" in ext:
        return {
            "category": provided_category or ext.get("category", "other"),
            "colour": provided_colour or ext.get("colour", ""),
            "brand": provided_brand or ext.get("brand", ""),
            "distinguishing_marks": list(ext.get("distinguishing_marks", [])),
            "is_high_value": bool(ext.get("is_high_value", False)),
            "contains_id": bool(ext.get("contains_id", False)),
            "provider": settings.llm_provider,
        }

    low = (description or "").lower()

    detected_category = (provided_category or "").strip().lower()
    if not detected_category or detected_category == "auto":
        detected_category = "other"
        for cat, keywords in CATEGORIES.items():
            if any(re.search(rf"\b{re.escape(kw)}\b", low) for kw in keywords):
                detected_category = cat
                break

    detected_colour = (provided_colour or "").strip().lower()
    if not detected_colour:
        for col in sorted(COLOURS, key=len, reverse=True):
            if re.search(rf"\b{re.escape(col)}\b", low):
                detected_colour = col
                break

    detected_brand = (provided_brand or "").strip()
    if not detected_brand:
        for br in BRANDS:
            if re.search(rf"\b{re.escape(br.lower())}\b", low):
                detected_brand = br
                break

    marks: list[str] = []
    mark_patterns = [
        r"(sticker[s]?[^,.;]*)",
        r"(scratch(?:es|ed)?[^,.;]*)",
        r"(dent(?:ed|s)?[^,.;]*)",
        r"(crack(?:ed|s)?[^,.;]*)",
        r"(engraved[^,.;]*)",
        r"(initial[s]?[^,.;]*)",
        r"(keychain[^,.;]*)",
        r"(case[^,.;]*)",
        r"(wallpaper[^,.;]*)",
        r"(strap[^,.;]*)",
        r"(patch[^,.;]*)",
        r"(tag[^,.;]*)",
    ]
    for pat in mark_patterns:
        for m in re.findall(pat, low):
            cleaned = m.strip()
            if cleaned and cleaned not in marks:
                marks.append(cleaned)

    contains_id = (
        detected_category in settings.id_categories
        or any(w in low for w in ("id card", "student id", "driver", "passport", "credit card", "debit card", "badge"))
    )
    is_high_value = (
        detected_category in settings.high_value_categories
        or contains_id
        or any(w in low for w in ("macbook", "iphone", "camera", "gold", "cash", "expensive", "laptop"))
    )

    return {
        "category": detected_category,
        "colour": detected_colour,
        "brand": detected_brand,
        "distinguishing_marks": marks[:6],
        "is_high_value": is_high_value,
        "contains_id": contains_id,
        "provider": "local",
    }


def generate_verification_questions(
    found_item: dict[str, Any],
    lost_item: dict[str, Any],
) -> list[dict[str, str]]:
    """
    Generate 2-3 private ownership questions based on the found item's hidden_details
    and distinguishing marks NOT disclosed publicly.
    """
    hidden: dict[str, Any] = found_item.get("hidden_details") or {}
    category = (found_item.get("category") or "item").lower()
    marks = found_item.get("distinguishing_marks") or []

    ext = _call_external_llm(
        "Generate 2-3 ownership verification questions as JSON {'questions': [{'id': 'q1', 'prompt': ..., 'field': ...}]} "
        "using ONLY hidden_details/non-public traits. Never reveal answers in prompts.",
        json.dumps({"category": category, "hidden_details": hidden, "marks": marks}),
    )
    if ext and isinstance(ext.get("questions"), list) and len(ext["questions"]) >= 2:
        return ext["questions"][:3]

    questions: list[dict[str, str]] = []
    field_prompts = {
        "wallpaper": "What is shown on the lockscreen or wallpaper?",
        "lockscreen": "Describe the lockscreen image or text on the device.",
        "contents": "List 1–2 specific items inside the bag/wallet/pocket that aren't visible from outside.",
        "stickers": "Describe any stickers, decals, or patches on the item and where they are placed.",
        "scratches": "Where is the most noticeable scratch, dent, or wear mark located?",
        "engraving": "Is there any engraving, name, or initials written inside or on the back? What does it say?",
        "serial_last4": "What are the last 4 characters of the serial number or ID number?",
        "keychain": "Describe the charm, lanyard, or keychain attached to it.",
        "case_detail": "What colour or design is the protective case or inner lining?",
    }

    for key, val in hidden.items():
        if not val:
            continue
        k_low = key.lower()
        prompt = field_prompts.get(
            k_low,
            f"What specific detail can you share regarding '{k_low.replace('_', ' ')}' on this {category}?",
        )
        questions.append({"id": f"q_{len(questions) + 1}", "field": key, "prompt": prompt})
        if len(questions) >= 3:
            break

    if len(questions) < 2 and marks:
        questions.append(
            {
                "id": f"q_{len(questions) + 1}",
                "field": "distinguishing_mark",
                "prompt": f"Describe a specific sticker, scratch, or custom mark on your {category}.",
            }
        )

    fallback_bank = [
        (
            "contents_or_inner",
            f"Describe any hidden contents, inner pocket item, or protective lining of your {category}.",
        ),
        (
            "wear_or_mark",
            f"Are there any scratches, stickers, initials, or wear marks on this {category}? Describe one.",
        ),
        (
            "unique_detail",
            f"Mention one non-public detail (e.g., wallpaper, tag, serial suffix, or accessory) unique to your {category}.",
        ),
    ]
    for field_name, prompt in fallback_bank:
        if len(questions) >= 3:
            break
        if all(q["field"] != field_name for q in questions):
            questions.append({"id": f"q_{len(questions) + 1}", "field": field_name, "prompt": prompt})

    return questions[:3]


def _token_overlap_score(expected: str, answer: str) -> float:
    exp_tokens = {
        t
        for t in re.findall(r"[a-z0-9]+", expected.lower())
        if len(t) > 2 and t not in {"the", "and", "with", "for", "inside", "has", "was", "are"}
    }
    ans_tokens = set(re.findall(r"[a-z0-9]+", answer.lower()))
    if not exp_tokens:
        return 0.5 if len(ans_tokens) >= 2 else 0.0
    hits = len(exp_tokens & ans_tokens)
    # Full substring match bonus
    if expected.lower().strip() in answer.lower().strip():
        return 1.0
    return min(1.0, hits / max(1, min(len(exp_tokens), 3)))


def evaluate_verification_answers(
    questions: list[dict[str, str]],
    answers: list[dict[str, str]],
    found_item: dict[str, Any],
) -> dict[str, Any]:
    """Score claimant's verification answers against hidden_details and marks."""
    hidden: dict[str, Any] = found_item.get("hidden_details") or {}
    marks: list[str] = found_item.get("distinguishing_marks") or []
    found_corpus = " ".join(
        [
            str(found_item.get("description", "")),
            " ".join(str(v) for v in hidden.values()),
            " ".join(marks),
        ]
    )

    ans_by_id = {a.get("id", ""): a.get("answer", "").strip() for a in answers}

    ext = _call_external_llm(
        "Grade ownership verification answers conservatively as JSON {'score': float 0..1, 'per_question': [...], 'reasoning': str}.",
        json.dumps({"questions": questions, "answers": answers, "hidden_details": hidden, "marks": marks}),
    )
    if ext and isinstance(ext.get("score"), (int, float)):
        score = max(0.0, min(1.0, float(ext["score"])))
        return {
            "score": round(score, 3),
            "passed": score >= 0.65,
            "doubtful": 0.40 <= score < 0.65,
            "per_question": ext.get("per_question", []),
            "reasoning": ext.get("reasoning", "Evaluated by LLM verification agent."),
        }

    per_q: list[dict[str, Any]] = []
    total_score = 0.0

    for q in questions:
        qid = q["id"]
        field = q["field"]
        user_ans = ans_by_id.get(qid, "")
        if not user_ans:
            per_q.append({"id": qid, "field": field, "score": 0.0, "reason": "No answer provided."})
            continue

        expected_val = str(hidden.get(field, ""))
        if not expected_val:
            # Compare against marks + full hidden details corpus
            expected_val = " ".join(str(v) for v in hidden.values()) or " ".join(marks) or found_corpus

        q_score = _token_overlap_score(expected_val, user_ans)
        # Penalize obviously generic guesses ("idk", "black", "yes", "nothing")
        if user_ans.lower() in {"idk", "don't know", "not sure", "none", "yes", "no", "n/a"}:
            q_score = 0.0

        per_q.append(
            {
                "id": qid,
                "field": field,
                "score": round(q_score, 3),
                "reason": "Matched private item details." if q_score >= 0.6 else "Did not match expected hidden detail.",
            }
        )
        total_score += q_score

    avg_score = round(total_score / max(1, len(questions)), 3)
    return {
        "score": avg_score,
        "passed": avg_score >= 0.65,
        "doubtful": 0.40 <= avg_score < 0.65,
        "per_question": per_q,
        "reasoning": (
            "Claimant accurately described private item attributes."
            if avg_score >= 0.65
            else "Claimant responses were inconclusive or contradicted hidden details."
        ),
    }
