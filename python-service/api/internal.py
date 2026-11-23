"""Internal API consumed by the Java management backend.

Every route is service-token protected and never opens a MySQL connection.
The public ``/api/v1`` routes remain separate.
"""

import json
import tempfile
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from api.internal_auth import require_internal_token
from api.internal_schemas import (
    InternalCatalogResponse,
    InternalDecisionPlanResponse,
    InternalExtractionResponse,
    InternalHealthResponse,
)
from api.stateless_service import (
    contract_version,
    extract_payload,
    rebuild_payload,
    terminology_catalog_payload,
)
from api.uploads import save_upload_pdf
from config.settings import load_api_config
from core.knowledge.terminology_decision import build_decision_plan


router = APIRouter(
    prefix="/internal/v1",
    dependencies=[Depends(require_internal_token)],
)


class RebuildRequest(BaseModel):
    raw: dict[str, Any]
    raw_text: str = ""
    file_name: str = ""
    pdf_path: str = ""
    learned_terms: list[dict[str, Any]] = Field(default_factory=list)
    manual_changes: list[dict[str, Any]] = Field(default_factory=list)


class TerminologyDecisionPlanRequest(BaseModel):
    review_id: int
    reviewer: str
    status: str
    selected_concept_id: str | None = None
    comment: str = ""
    review: dict[str, Any]
    concept_exists: bool | None = None
    contract_version: int | None = None


def _json_list(value, field_name):
    if value in (None, ""):
        return []
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=400, detail=f"{field_name} must be a JSON array"
        ) from exc
    if not isinstance(parsed, list):
        raise HTTPException(
            status_code=400, detail=f"{field_name} must be a JSON array"
        )
    return parsed


@router.get("/health", response_model=InternalHealthResponse)
def health():
    return {
        "status": "ok",
        "stateless": True,
        "contract_version": contract_version(),
    }


@router.post("/extract", response_model=InternalExtractionResponse)
def extract(
    file: UploadFile = File(...),
    mode: str | None = Query(None),
    bp_llm: bool | None = Query(None),
    learned_terms: str | None = Form(None),
    manual_changes: str | None = Form(None),
):
    config = load_api_config()
    with tempfile.TemporaryDirectory(prefix="medical_internal_") as tmp:
        path = save_upload_pdf(
            file, tmp, config.max_upload_bytes, config.max_upload_mb
        )
        payload = extract_payload(
            path,
            learned_terms=_json_list(learned_terms, "learned_terms"),
            manual_changes=_json_list(manual_changes, "manual_changes"),
            mode=mode,
            bp_llm=bp_llm,
        )
    if payload.get("status") != "success":
        raise HTTPException(status_code=422, detail=payload)
    return payload


@router.post("/rebuild", response_model=InternalExtractionResponse)
def rebuild(request: RebuildRequest):
    payload = rebuild_payload(
        request.raw,
        raw_text=request.raw_text,
        file_name=request.file_name,
        pdf_path=request.pdf_path,
        learned_terms=request.learned_terms,
        manual_changes=request.manual_changes,
    )
    if payload.get("status") != "success":
        raise HTTPException(status_code=422, detail=payload)
    return payload


@router.get(
    "/terminology/catalog",
    response_model=InternalCatalogResponse,
)
def terminology_catalog():
    return terminology_catalog_payload()


@router.post(
    "/terminology/decision-plan",
    response_model=InternalDecisionPlanResponse,
)
def terminology_decision_plan(request: TerminologyDecisionPlanRequest):
    try:
        return build_decision_plan(request.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
