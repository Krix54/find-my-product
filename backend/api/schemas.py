"""Pydantic schemas with strict privacy guarantees (never expose phone numbers or pre-verification secrets)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class PublicUserOut(BaseModel):
    id: str
    name: str
    email: str
    role: Literal["owner", "finder", "staff"]


class ExtractPreviewIn(BaseModel):
    report_type: Literal["lost", "found"] = "lost"
    description: str = Field(..., min_length=3)
    category: str | None = None
    colour: str | None = None
    brand: str | None = None
    distinguishing_marks: list[str] = Field(default_factory=list)
    hidden_details: dict[str, Any] = Field(default_factory=dict)


class ExtractPreviewOut(BaseModel):
    cleaned_description: str
    category: str
    colour: str
    brand: str
    distinguishing_marks: list[str]
    is_high_value: bool
    contains_id: bool
    intake_questions: list[str]


class ImageAnalyzeIn(BaseModel):
    photo_base64: str
    description: str = ""
    report_type: Literal["lost", "found"] = "found"


class ImageAnalyzeOut(BaseModel):
    message: str
    dominant_colour: str
    width: int
    height: int
    pii_redacted: bool
    redaction_notes: list[str]
    suggested_category: str
    suggested_brand: str
    distinguishing_marks: list[str]
    redacted_preview_base64: str


class ReportCreateIn(BaseModel):
    report_type: Literal["lost", "found"]
    reporter_id: str
    description: str = Field(..., min_length=3)
    category: str | None = None
    colour: str | None = None
    brand: str | None = None
    distinguishing_marks: list[str] = Field(default_factory=list)
    hidden_details: dict[str, Any] = Field(default_factory=dict)
    time_start: datetime
    time_end: datetime
    location_name: str
    latitude: float
    longitude: float
    photo_base64: str | None = None
    redaction_boxes: list[list[float]] = Field(default_factory=list)


class ReportCorrectionIn(BaseModel):
    description: str | None = None
    category: str | None = None
    colour: str | None = None
    brand: str | None = None
    distinguishing_marks: list[str] | None = None


class ItemPublicOut(BaseModel):
    id: str
    report_type: Literal["lost", "found"]
    reporter_id: str
    reporter_name: str
    status: str
    description: str
    category: str
    colour: str
    brand: str
    distinguishing_marks: list[str]
    hidden_details: dict[str, Any]
    hidden_details_masked: bool = False
    user_corrected: bool
    intake_questions: list[str]
    photo_url: str | None = None
    photo_masked: bool = False
    pii_redacted: bool = False
    redaction_notes: list[str] = Field(default_factory=list)
    is_high_value: bool
    contains_id: bool
    time_start: datetime
    time_end: datetime
    location_name: str
    latitude: float
    longitude: float
    created_at: datetime


class VerificationAnswerIn(BaseModel):
    id: str
    answer: str


class VerificationSubmitIn(BaseModel):
    claimant_id: str
    answers: list[VerificationAnswerIn]


class StaffReviewIn(BaseModel):
    staff_id: str
    decision: Literal["approve", "reject"]
    note: str = ""


class HandoverScheduleIn(BaseModel):
    actor_id: str
    pickup_location: str = "Main Campus Lost & Found Desk (Student Center Room 102)"
    pickup_window_start: datetime | None = None
    pickup_window_end: datetime | None = None


class HandoverConfirmIn(BaseModel):
    staff_id: str
    qr_token: str | None = None
    otp_code: str | None = None
