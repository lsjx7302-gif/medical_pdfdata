"""Response schemas for the FastAPI service."""

from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    database: str | None = None
    icd_api: str | None = None
    error: str | None = None


class ExtractResponse(BaseModel):
    status: str
    file_name: str
    patient_internal_id: str | None = None
    visit_internal_id: str | None = None
    summary: dict[str, Any] = Field(default_factory=dict)
    report_rows: dict[str, Any] = Field(default_factory=dict)
    counts: dict[str, int] = Field(default_factory=dict)
    db_status: str | None = None
    db_error: str | None = None
    archive_status: str | None = None
    error: str | None = None
    raw: dict[str, Any] | None = None


class BatchResponse(BaseModel):
    total: int
    success: int
    failed: int
    results: list[ExtractResponse] = Field(default_factory=list)


class PatientListResponse(BaseModel):
    total: int = 0
    items: list[dict[str, Any]] = Field(default_factory=list)


class PatientDetailResponse(BaseModel):
    patient_id: str
    patient: dict[str, Any] | None = None
    visits: list[dict[str, Any]] = Field(default_factory=list)
    report_rows: dict[str, Any] = Field(default_factory=dict)
    counts: dict[str, int] = Field(default_factory=dict)


class VisitDetailResponse(BaseModel):
    visit_id: str
    patient: dict[str, Any] | None = None
    events: list[dict[str, Any]] = Field(default_factory=list)
    blood_pressure: list[dict[str, Any]] = Field(default_factory=list)
    diagnosis: list[dict[str, Any]] = Field(default_factory=list)
    report_rows: dict[str, Any] = Field(default_factory=dict)
    counts: dict[str, int] = Field(default_factory=dict)
