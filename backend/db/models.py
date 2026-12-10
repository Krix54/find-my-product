"""SQLAlchemy ORM models supporting PostgreSQL+pgvector and local SQLite fallback."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    TypeDecorator,
)
from sqlalchemy.orm import DeclarativeBase, relationship

try:
    from pgvector.sqlalchemy import Vector as PgVectorType
except Exception:  # pragma: no cover
    PgVectorType = None


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class PortableVector(TypeDecorator):
    """Stores float vectors in pgvector on PostgreSQL and JSON text on SQLite."""

    impl = Text
    cache_ok = True

    def __init__(self, dim: int) -> None:
        super().__init__()
        self.dim = dim

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql" and PgVectorType is not None:
            return dialect.type_descriptor(PgVectorType(self.dim))
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value: list[float] | None, dialect):
        if value is None:
            return None
        if dialect.name == "postgresql" and PgVectorType is not None:
            return [float(x) for x in value]
        return json.dumps([float(x) for x in value])

    def process_result_value(self, value: Any, dialect):
        if value is None:
            return None
        if isinstance(value, str):
            return json.loads(value)
        return [float(x) for x in value]


class JsonField(TypeDecorator):
    """Portable JSON column stored as JSONB/JSON or TEXT."""

    impl = Text
    cache_ok = True

    def __init__(self, default_factory=dict) -> None:
        super().__init__()
        self.default_factory = default_factory

    def process_bind_param(self, value: Any, dialect):
        if value is None:
            value = self.default_factory()
        return json.dumps(value)

    def process_result_value(self, value: Any, dialect):
        if value is None:
            return self.default_factory()
        if isinstance(value, str):
            return json.loads(value)
        return value


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=new_uuid)
    name = Column(String(120), nullable=False)
    email = Column(String(200), unique=True, nullable=False)
    phone_private = Column(String(40), nullable=True)  # NEVER shared across users
    role = Column(String(20), nullable=False, default="owner")  # owner | finder | staff
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class Item(Base):
    __tablename__ = "items"

    id = Column(String(36), primary_key=True, default=new_uuid)
    report_type = Column(String(10), nullable=False)  # lost | found
    reporter_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(20), nullable=False, default="open")  # open | matched | returned | closed
    description = Column(Text, nullable=False)
    category = Column(String(60), nullable=False, default="other")
    colour = Column(String(60), nullable=False, default="")
    brand = Column(String(80), nullable=False, default="")
    distinguishing_marks = Column(JsonField(list), nullable=False, default=list)
    hidden_details = Column(JsonField(dict), nullable=False, default=dict)
    ai_extracted = Column(JsonField(dict), nullable=False, default=dict)
    user_corrected = Column(Boolean, nullable=False, default=False)
    intake_questions = Column(JsonField(list), nullable=False, default=list)

    photo_path = Column(Text, nullable=True)
    redacted_photo_path = Column(Text, nullable=True)
    pii_redacted = Column(Boolean, nullable=False, default=False)
    redaction_notes = Column(JsonField(list), nullable=False, default=list)

    is_high_value = Column(Boolean, nullable=False, default=False)
    contains_id = Column(Boolean, nullable=False, default=False)

    time_start = Column(DateTime(timezone=True), nullable=False)
    time_end = Column(DateTime(timezone=True), nullable=False)
    location_name = Column(String(200), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)

    clip_embedding = Column(PortableVector(512), nullable=True)
    text_embedding = Column(PortableVector(384), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    reporter = relationship("User", foreign_keys=[reporter_id])


class Case(Base):
    __tablename__ = "cases"

    id = Column(String(36), primary_key=True, default=new_uuid)
    lost_item_id = Column(String(36), ForeignKey("items.id", ondelete="SET NULL"), nullable=True)
    found_item_id = Column(String(36), ForeignKey("items.id", ondelete="SET NULL"), nullable=True)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    finder_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    state = Column(String(30), nullable=False, default="Open")
    match_score = Column(Float, nullable=False, default=0.0)
    image_similarity = Column(Float, nullable=False, default=0.0)
    text_similarity = Column(Float, nullable=False, default=0.0)
    time_plausibility = Column(Float, nullable=False, default=0.0)
    distance_meters = Column(Float, nullable=True)
    match_reasons = Column(JsonField(list), nullable=False, default=list)

    requires_staff_approval = Column(Boolean, nullable=False, default=False)
    staff_approved = Column(Boolean, nullable=False, default=False)
    staff_reviewer_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    staff_decision_note = Column(Text, nullable=True)

    attempt_count = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=3)
    workflow_trace = Column(JsonField(list), nullable=False, default=list)

    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
    returned_at = Column(DateTime(timezone=True), nullable=True)

    lost_item = relationship("Item", foreign_keys=[lost_item_id])
    found_item = relationship("Item", foreign_keys=[found_item_id])
    owner = relationship("User", foreign_keys=[owner_id])
    finder = relationship("User", foreign_keys=[finder_id])


class VerificationSession(Base):
    __tablename__ = "verification_sessions"

    id = Column(String(36), primary_key=True, default=new_uuid)
    case_id = Column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=False)
    attempt_number = Column(Integer, nullable=False, default=1)
    questions = Column(JsonField(list), nullable=False, default=list)
    answers = Column(JsonField(list), nullable=False, default=list)
    evaluation = Column(JsonField(dict), nullable=False, default=dict)
    score = Column(Float, nullable=False, default=0.0)
    passed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    case_id = Column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=True)
    channel = Column(String(20), nullable=False, default="in_app")
    title = Column(String(200), nullable=False)
    body = Column(Text, nullable=False)
    is_read = Column(Boolean, nullable=False, default=False)
    metadata_json = Column("metadata", JsonField(dict), nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class EmailOutbox(Base):
    __tablename__ = "email_outbox"

    id = Column(String(36), primary_key=True, default=new_uuid)
    recipient_email = Column(String(200), nullable=False)
    case_id = Column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=True)
    subject = Column(String(250), nullable=False)
    body = Column(Text, nullable=False)
    status = Column(String(30), nullable=False, default="sent")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class Handover(Base):
    __tablename__ = "handovers"

    id = Column(String(36), primary_key=True, default=new_uuid)
    case_id = Column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), unique=True, nullable=False)
    pickup_location = Column(String(200), nullable=False)
    pickup_window_start = Column(DateTime(timezone=True), nullable=False)
    pickup_window_end = Column(DateTime(timezone=True), nullable=False)
    qr_token = Column(String(128), unique=True, nullable=False)
    qr_svg = Column(Text, nullable=False)
    otp_code_hash = Column(String(128), nullable=False)
    otp_preview = Column(String(12), nullable=False)
    used = Column(Boolean, nullable=False, default=False)
    confirmed_by_staff_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    confirmed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=new_uuid)
    case_id = Column(String(36), ForeignKey("cases.id", ondelete="CASCADE"), nullable=True)
    actor_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_role = Column(String(30), nullable=False)
    action = Column(String(80), nullable=False)
    details = Column(JsonField(dict), nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
