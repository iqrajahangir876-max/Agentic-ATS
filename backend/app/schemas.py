"""Pydantic v2 request/response schemas."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$"


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterIn(BaseModel):
    email: str = Field(pattern=EMAIL_PATTERN, max_length=255)
    password: str = Field(min_length=6, max_length=128)
    full_name: str = ""


class LoginIn(BaseModel):
    email: str = Field(pattern=EMAIL_PATTERN, max_length=255)
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: str


class JobIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=20)
    location: str | None = None


class StructuredJD(BaseModel):
    must_have: list[str] = []
    nice_to_have: list[str] = []
    min_years: float = 0
    education: str | None = None


class JobOut(ORM):
    id: int
    title: str
    description: str
    location: str | None
    structured: dict
    structured_edited: bool
    created_at: datetime
    updated_at: datetime


class FieldOut(ORM):
    id: int
    field: str
    value: str
    source_page: int
    char_start: int
    char_end: int
    confidence: float


class CandidateSummary(ORM):
    id: int
    name: str
    location: str | None
    years_experience: float
    skills: list
    titles: list
    education_level: str | None
    file_name: str
    file_type: str
    used_ocr: bool
    parse_warnings: list
    injection_flags: list
    sensitive_flags: list
    created_at: datetime


class CandidateDetail(CandidateSummary):
    email: str | None
    phone: str | None
    fields: list[FieldOut]
    parsed: dict
    full_text: str


class RankingIn(BaseModel):
    job_id: int
    weights: dict[str, float] | None = None
    filters: dict | None = None


class RerankIn(BaseModel):
    weights: dict[str, float]


class DecisionIn(BaseModel):
    to_stage: str
    reason: str = Field(min_length=3, max_length=2000)


class ApproveRunIn(BaseModel):
    note: str = Field(default="Reviewed shortlist", max_length=1000)


class SettingsIn(BaseModel):
    weights: dict[str, float] | None = None
    llm_enabled: bool | None = None
    openrouter_model: str | None = None
    retention_days: int | None = Field(default=None, ge=1, le=3650)


TokenOut.model_rebuild()
