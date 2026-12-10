"""Seed realistic college/event sample data across all FindBack case states."""

from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone

from PIL import Image, ImageDraw
from sqlalchemy.orm import Session

from backend.agents.state import CaseState
from backend.db.models import AuditLog, Case, EmailOutbox, Handover, Item, Notification, User, VerificationSession
from backend.services.embeddings import build_item_embedding_text, embed_image, embed_text
from backend.services.privacy import save_item_photo
from backend.services.qr_otp import generate_otp_and_hash, generate_qr_token, render_qr_svg


def _make_sample_photo(kind: str, primary_rgb: tuple[int, int, int], accent_rgb: tuple[int, int, int]) -> bytes:
    img = Image.new("RGB", (320, 220), (242, 245, 250))
    d = ImageDraw.Draw(img)
    if kind == "headphones":
        d.arc([85, 35, 235, 175], start=180, end=360, fill=primary_rgb, width=16)
        d.ellipse([65, 105, 115, 175], fill=primary_rgb, outline=accent_rgb, width=4)
        d.ellipse([205, 105, 255, 175], fill=primary_rgb, outline=accent_rgb, width=4)
    elif kind == "id_card":
        d.rounded_rectangle([40, 35, 280, 185], radius=14, fill=(255, 255, 255), outline=primary_rgb, width=4)
        d.rectangle([55, 65, 115, 145], fill=accent_rgb)  # Portrait box
        d.rectangle([130, 70, 260, 88], fill=primary_rgb)
        d.rectangle([130, 108, 250, 126], fill=(100, 116, 139))
        d.rectangle([130, 142, 235, 160], fill=(30, 41, 59))
    elif kind == "bottle":
        d.rounded_rectangle([120, 45, 200, 190], radius=18, fill=primary_rgb, outline=accent_rgb, width=4)
        d.rectangle([135, 25, 185, 48], fill=(30, 41, 59))
    else:  # backpack
        d.rounded_rectangle([90, 40, 230, 190], radius=24, fill=primary_rgb, outline=accent_rgb, width=4)
        d.rounded_rectangle([115, 110, 205, 170], radius=10, fill=accent_rgb)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def seed_sample_data(db: Session) -> None:
    if db.query(User).count() > 0:
        return

    now = datetime.now(timezone.utc)

    maya = User(
        id="user-owner-maya",
        name="Maya Lin",
        email="maya.lin@campus.edu",
        phone_private="+1-555-0101",
        role="owner",
    )
    alex = User(
        id="user-owner-alex",
        name="Alex Rivera",
        email="alex.rivera@campus.edu",
        phone_private="+1-555-0102",
        role="owner",
    )
    sam = User(
        id="user-finder-sam",
        name="Sam Patel",
        email="sam.patel@campus.edu",
        phone_private="+1-555-0103",
        role="finder",
    )
    elena = User(
        id="user-staff-elena",
        name="Elena Brooks (Desk Staff)",
        email="desk.staff@campus.edu",
        phone_private="+1-555-0100",
        role="staff",
    )
    db.add_all([maya, alex, sam, elena])
    db.flush()

    # 1. Returned Bottle Case (for realistic Dashboard recovery metrics)
    bottle_bytes = _make_sample_photo("bottle", (16, 185, 129), (6, 95, 70))
    b_raw, b_url, b_red, b_notes = save_item_photo(bottle_bytes, "bottle", "Green Hydro Flask bottle")
    lost_bottle = Item(
        id="item-lost-bottle",
        report_type="lost",
        reporter_id=alex.id,
        status="returned",
        description="Green Hydro Flask 32oz water bottle left after lecture",
        category="bottle",
        colour="green",
        brand="Hydro Flask",
        distinguishing_marks=["mountain sticker on base"],
        hidden_details={"stickers": "mountain sticker on base"},
        time_start=now - timedelta(hours=18),
        time_end=now - timedelta(hours=16),
        location_name="Main Library",
        latitude=37.4275,
        longitude=-122.1697,
        text_embedding=embed_text(
            build_item_embedding_text("Green Hydro Flask 32oz water bottle", "bottle", "green", "Hydro Flask", ["mountain sticker"], "Main Library")
        ),
        created_at=now - timedelta(hours=15),
    )
    found_bottle = Item(
        id="item-found-bottle",
        report_type="found",
        reporter_id=sam.id,
        status="returned",
        description="Found green Hydro Flask bottle near 2nd floor study carrels",
        category="bottle",
        colour="green",
        brand="Hydro Flask",
        distinguishing_marks=["mountain sticker on base"],
        hidden_details={"stickers": "blue mountain sticker on bottom", "scratches": "small dent near rim"},
        photo_path=b_raw,
        redacted_photo_path=b_url,
        pii_redacted=b_red,
        redaction_notes=b_notes,
        time_start=now - timedelta(hours=15, minutes=30),
        time_end=now - timedelta(hours=15),
        location_name="Main Library",
        latitude=37.4276,
        longitude=-122.1696,
        clip_embedding=embed_image(bottle_bytes),
        text_embedding=embed_text(
            build_item_embedding_text("green Hydro Flask bottle study carrels", "bottle", "green", "Hydro Flask", ["mountain sticker"], "Main Library")
        ),
        created_at=now - timedelta(hours=14),
    )
    db.add_all([lost_bottle, found_bottle])
    db.flush()

    case_returned = Case(
        id="case-returned-bottle",
        lost_item_id=lost_bottle.id,
        found_item_id=found_bottle.id,
        owner_id=alex.id,
        finder_id=sam.id,
        state=CaseState.RETURNED.value,
        match_score=0.91,
        image_similarity=0.0,
        text_similarity=0.89,
        time_plausibility=0.95,
        distance_meters=15.0,
        match_reasons=["Category match: bottle", "Brand match: Hydro Flask", "Location distance: 15m"],
        attempt_count=1,
        workflow_trace=["intake", "matching", "verification:passed", "handover:returned"],
        created_at=now - timedelta(hours=14),
        returned_at=now - timedelta(hours=9),
    )
    db.add(case_returned)
    qr_t = generate_qr_token()
    otp_p, otp_h = generate_otp_and_hash()
    db.add(
        Handover(
            case_id=case_returned.id,
            pickup_location="Main Campus Lost & Found Desk",
            pickup_window_start=now - timedelta(hours=11),
            pickup_window_end=now - timedelta(hours=8),
            qr_token=qr_t,
            qr_svg=render_qr_svg(qr_t),
            otp_code_hash=otp_h,
            otp_preview=otp_p,
            used=True,
            confirmed_by_staff_id=elena.id,
            confirmed_at=now - timedelta(hours=9),
        )
    )

    # 2. Possible Match Case (Black Sony Headphones at Student Union)
    hp_bytes = _make_sample_photo("headphones", (30, 41, 59), (99, 102, 241))
    hp_raw, hp_url, hp_red, hp_notes = save_item_photo(hp_bytes, "headphones", "Black Sony wireless headphones")
    lost_hp = Item(
        id="item-lost-headphones",
        report_type="lost",
        reporter_id=maya.id,
        status="open",
        description="Matte black Sony WH-1000XM5 over-ear headphones left on cafe table",
        category="headphones",
        colour="black",
        brand="Sony",
        distinguishing_marks=["scuff on right earcup"],
        is_high_value=True,
        time_start=now - timedelta(hours=5),
        time_end=now - timedelta(hours=4),
        location_name="Student Union Cafe",
        latitude=37.4241,
        longitude=-122.1704,
        clip_embedding=embed_image(hp_bytes),
        text_embedding=embed_text(
            build_item_embedding_text("Matte black Sony WH-1000XM5 over-ear headphones cafe table", "headphones", "black", "Sony", ["scuff on right earcup"], "Student Union Cafe")
        ),
        created_at=now - timedelta(hours=3, minutes=30),
    )
    found_hp = Item(
        id="item-found-headphones",
        report_type="found",
        reporter_id=sam.id,
        status="open",
        description="Found black Sony wireless over-ear headset inside protective pouch",
        category="headphones",
        colour="black",
        brand="Sony",
        distinguishing_marks=["tiny scuff on right hinge", "silver carabiner on pouch"],
        hidden_details={
            "scratches": "tiny scuff mark on the right earcup hinge",
            "case_detail": "navy blue fabric carrying case with a silver carabiner clip",
            "contents": "short USB-C charging cable inside mesh pocket",
        },
        is_high_value=True,
        photo_path=hp_raw,
        redacted_photo_path=hp_url,
        pii_redacted=hp_red,
        redaction_notes=hp_notes,
        time_start=now - timedelta(hours=3, minutes=45),
        time_end=now - timedelta(hours=3, minutes=15),
        location_name="Student Union",
        latitude=37.4244,
        longitude=-122.1701,
        clip_embedding=embed_image(hp_bytes),
        text_embedding=embed_text(
            build_item_embedding_text("black Sony wireless over-ear headset protective pouch", "headphones", "black", "Sony", ["tiny scuff"], "Student Union")
        ),
        created_at=now - timedelta(hours=3),
    )
    db.add_all([lost_hp, found_hp])
    db.flush()

    case_hp = Case(
        id="case-match-headphones",
        lost_item_id=lost_hp.id,
        found_item_id=found_hp.id,
        owner_id=maya.id,
        finder_id=sam.id,
        state=CaseState.POSSIBLE_MATCH.value,
        match_score=0.89,
        image_similarity=0.98,
        text_similarity=0.79,
        time_plausibility=0.95,
        distance_meters=42.0,
        match_reasons=[
            "Category match: headphones",
            "Colour match: black",
            "Brand match: Sony",
            "Image similarity (CLIP): 0.98",
            "Time plausible: found 0.2h after loss window.",
            "Location distance: 42m (Student Union Cafe <-> Student Union)",
        ],
        requires_staff_approval=True,
        workflow_trace=["langgraph:intake_checked", "langgraph:matching_found_1", "langgraph:case_possible_match"],
        created_at=now - timedelta(hours=3),
    )
    db.add(case_hp)

    # 3. Escalated Case (ID Card with automatic PII GaussianBlur redaction)
    id_bytes = _make_sample_photo("id_card", (37, 99, 235), (203, 213, 225))
    id_raw, id_url, id_red, id_notes = save_item_photo(
        id_bytes, "id_card", "University Student ID card with photo and ID number"
    )
    lost_id = Item(
        id="item-lost-idcard",
        report_type="lost",
        reporter_id=alex.id,
        status="open",
        description="Lost University student ID card near Engineering Hall lobby",
        category="id_card",
        colour="blue",
        brand="",
        distinguishing_marks=["clear lanyard sleeve"],
        is_high_value=True,
        contains_id=True,
        time_start=now - timedelta(hours=7),
        time_end=now - timedelta(hours=6),
        location_name="Engineering Hall",
        latitude=37.4282,
        longitude=-122.1731,
        text_embedding=embed_text(
            build_item_embedding_text("University student ID card Engineering Hall", "id_card", "blue", "", ["clear lanyard"], "Engineering Hall")
        ),
        created_at=now - timedelta(hours=5),
    )
    found_id = Item(
        id="item-found-idcard",
        report_type="found",
        reporter_id=sam.id,
        status="open",
        description="Found student ID card in clear holder outside Engineering Hall",
        category="id_card",
        colour="blue",
        brand="",
        distinguishing_marks=["clear sleeve with gold star sticker"],
        hidden_details={
            "serial_last4": "4829",
            "stickers": "gold star sticker on the back of the clear sleeve",
        },
        is_high_value=True,
        contains_id=True,
        photo_path=id_raw,
        redacted_photo_path=id_url,
        pii_redacted=id_red,
        redaction_notes=id_notes,
        time_start=now - timedelta(hours=5, minutes=45),
        time_end=now - timedelta(hours=5, minutes=30),
        location_name="Engineering Hall",
        latitude=37.4283,
        longitude=-122.1730,
        clip_embedding=embed_image(id_bytes),
        text_embedding=embed_text(
            build_item_embedding_text("student ID card clear holder Engineering Hall", "id_card", "blue", "", ["gold star"], "Engineering Hall")
        ),
        created_at=now - timedelta(hours=4, minutes=30),
    )
    db.add_all([lost_id, found_id])
    db.flush()

    case_id_esc = Case(
        id="case-escalated-idcard",
        lost_item_id=lost_id.id,
        found_item_id=found_id.id,
        owner_id=alex.id,
        finder_id=sam.id,
        state=CaseState.ESCALATED.value,
        match_score=0.84,
        image_similarity=0.0,
        text_similarity=0.81,
        time_plausibility=0.95,
        distance_meters=14.0,
        match_reasons=[
            "Category match: id_card",
            "Time plausible: found 0.2h after loss window.",
            "Location distance: 14m (Engineering Hall <-> Engineering Hall)",
        ],
        requires_staff_approval=True,
        staff_approved=False,
        attempt_count=1,
        workflow_trace=["intake", "matching", "verification:passed_needs_staff_approval"],
        created_at=now - timedelta(hours=4),
    )
    db.add(case_id_esc)
    db.add(
        VerificationSession(
            case_id=case_id_esc.id,
            attempt_number=1,
            questions=[
                {"id": "q_1", "field": "serial_last4", "prompt": "What are the last 4 characters of the ID number?"},
                {"id": "q_2", "field": "stickers", "prompt": "Describe any sticker on the sleeve."},
            ],
            answers=[{"id": "q_1", "answer": "4829"}, {"id": "q_2", "answer": "gold star sticker on back"}],
            evaluation={"score": 0.95, "passed": True, "reasoning": "Exact ID suffix and sleeve sticker match."},
            score=0.95,
            passed=True,
        )
    )

    # 4. Open Lost Item + Unmatched Found Backpack
    bp_bytes = _make_sample_photo("backpack", (30, 64, 175), (147, 197, 253))
    bp_raw, bp_url, bp_red, bp_notes = save_item_photo(bp_bytes, "backpack", "Navy blue Herschel backpack")
    found_bp = Item(
        id="item-found-backpack",
        report_type="found",
        reporter_id=sam.id,
        status="open",
        description="Navy blue Herschel canvas backpack found on Main Library 3rd floor",
        category="backpack",
        colour="navy",
        brand="Herschel",
        distinguishing_marks=["brass buckle strap"],
        hidden_details={
            "contents": "green spiral notebook and TI-84 calculator",
            "stickers": "NASA sticker inside front zipper pocket",
        },
        photo_path=bp_raw,
        redacted_photo_path=bp_url,
        pii_redacted=bp_red,
        redaction_notes=bp_notes,
        time_start=now - timedelta(hours=2),
        time_end=now - timedelta(hours=1),
        location_name="Main Library",
        latitude=37.4274,
        longitude=-122.1698,
        clip_embedding=embed_image(bp_bytes),
        text_embedding=embed_text(
            build_item_embedding_text("Navy blue Herschel canvas backpack Main Library", "backpack", "navy", "Herschel", ["brass buckle"], "Main Library")
        ),
    )
    lost_charger = Item(
        id="item-lost-charger",
        report_type="lost",
        reporter_id=maya.id,
        status="open",
        description="White Apple 67W USB-C MacBook charger left in Science Auditorium seat B12",
        category="charger",
        colour="white",
        brand="Apple",
        distinguishing_marks=["blue tape around cable end"],
        time_start=now - timedelta(hours=6),
        time_end=now - timedelta(hours=5),
        location_name="Science Auditorium",
        latitude=37.4260,
        longitude=-122.1715,
        text_embedding=embed_text(
            build_item_embedding_text("White Apple 67W USB-C MacBook charger Science Auditorium", "charger", "white", "Apple", ["blue tape"], "Science Auditorium")
        ),
    )
    db.add_all([found_bp, lost_charger])
    db.flush()

    # 5. Vehicle & Household sample items so every category group is represented
    lost_vehicle = Item(
        id="item-lost-helmet",
        report_type="lost",
        reporter_id=alex.id,
        status="open",
        description="Matte red bicycle helmet and e-scooter lock key left near Campus Stadium Gate B",
        category="vehicle",
        colour="red",
        brand="Giro",
        distinguishing_marks=["reflective strip on rear"],
        time_start=now - timedelta(hours=4),
        time_end=now - timedelta(hours=3),
        location_name="Campus Stadium Gate B",
        latitude=37.4345,
        longitude=-122.1610,
        text_embedding=embed_text(
            build_item_embedding_text("Matte red bicycle helmet e-scooter lock key", "vehicle", "red", "Giro", ["reflective strip"], "Campus Stadium Gate B")
        ),
    )
    found_household = Item(
        id="item-found-umbrella",
        report_type="found",
        reporter_id=sam.id,
        status="open",
        description="Black compact folding umbrella and stainless steel lunchbox found in Student Union Cafe",
        category="household",
        colour="black",
        brand="Repel",
        distinguishing_marks=["wooden handle"],
        hidden_details={"contents": "blue silicone band around lunchbox lid"},
        time_start=now - timedelta(hours=2),
        time_end=now - timedelta(hours=1),
        location_name="Student Union Cafe",
        latitude=37.4241,
        longitude=-122.1704,
        text_embedding=embed_text(
            build_item_embedding_text("Black compact folding umbrella stainless steel lunchbox", "household", "black", "Repel", ["wooden handle"], "Student Union Cafe")
        ),
    )
    db.add_all([lost_vehicle, found_household])
    db.flush()

    db.add(
        Case(
            id="case-open-charger",
            lost_item_id=lost_charger.id,
            owner_id=maya.id,
            state=CaseState.OPEN.value,
            workflow_trace=["langgraph:intake_checked", "langgraph:matching_found_0", "langgraph:case_open"],
        )
    )
    db.add(
        Case(
            id="case-open-vehicle",
            lost_item_id=lost_vehicle.id,
            owner_id=alex.id,
            state=CaseState.OPEN.value,
            workflow_trace=["langgraph:intake_checked", "langgraph:matching_found_0", "langgraph:case_open"],
        )
    )

    # Seed notifications & email outbox
    db.add_all(
        [
            Notification(
                user_id=maya.id,
                case_id=case_hp.id,
                channel="in_app",
                title="Possible match found for your Sony headphones",
                body="Confidence 89%. Complete ownership verification questions to proceed.",
            ),
            EmailOutbox(
                recipient_email=maya.email,
                case_id=case_hp.id,
                subject="[FindBack] Possible match found for your Sony headphones",
                body="FindBack matched your lost Sony WH-1000XM5 report (89% confidence). Open FindBack to verify ownership.",
            ),
            Notification(
                user_id=elena.id,
                case_id=case_id_esc.id,
                channel="in_app",
                title="Staff review required: Student ID Card",
                body="ID document passed claimant verification and awaits Desk Staff approval.",
            ),
            AuditLog(
                case_id=case_id_esc.id,
                actor_id=sam.id,
                actor_role="finder",
                action="pii_auto_redacted",
                details={"notes": id_notes},
            ),
        ]
    )
    db.commit()
