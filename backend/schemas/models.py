"""Pydantic request/response schemas for the REST API."""
from __future__ import annotations

from datetime import date
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from ..engine.vehicle_profile import VehicleProfile


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., max_length=4000)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)
    subsystem: Optional[str] = Field(None, description="Optional metadata filter, e.g. 'Front Disc Brake'")


class Citation(BaseModel):
    model_config = {"extra": "allow"}
    citation_id: Optional[str] = None
    printed_page: Optional[str] = None
    pdf_page: Optional[int] = None
    section: Optional[str] = None
    subsystem: Optional[str] = None
    content_type: Optional[str] = None
    text: str = ""


class AskResponse(BaseModel):
    model_config = {"extra": "allow"}
    question: str
    answer: str
    answer_mode: str
    sufficient_evidence: bool
    knowledge_gaps: list[dict[str, Any]] = []
    safety_note: Optional[str] = None
    citations: list[Citation] = []
    llm: dict[str, Any] = {}
    retrieval: dict[str, Any] = {}


class TroubleshootRequest(BaseModel):
    symptoms: str = Field(..., min_length=3, max_length=1000)


class EvaluateRequest(BaseModel):
    profile: Optional[VehicleProfile] = Field(None, description="If omitted, the saved vehicle profile is used")
    as_of: Optional[date] = Field(None, description="Evaluation date (defaults to today)")
    narrative: bool = False


class ProfileResponse(BaseModel):
    exists: bool
    profile: Optional[VehicleProfile] = None
    updated_at: Optional[str] = None


class IngestRequest(BaseModel):
    force: bool = False


class ApiMessage(BaseModel):
    ok: bool = True
    message: str
