"""Response contracts for the token-protected internal API.

These models are the machine-readable half of the Java <-> Python contract.
Every field Java's DTOs consume must be declared here; the OpenAPI snapshot in
``docs/contracts`` is generated from them and checked by both test suites.
"""

from typing import Any

from pydantic import BaseModel, Field


class InternalHealthResponse(BaseModel):
    status: str
    stateless: bool
    contract_version: int


class OverlayPayload(BaseModel):
    # manual_change.id is BIGINT on the Java side, so IDs may arrive as ints.
    applied_change_ids: list[int | str] = Field(default_factory=list)
    orphan_change_ids: list[int | str] = Field(default_factory=list)
    revision: int = 0


class InternalExtractionResponse(BaseModel):
    contract_version: int
    status: str
    file_name: str
    pdf_path: str
    chunks: int | None = None
    patient: dict[str, Any] = Field(default_factory=dict)
    patient_id: str | None = None
    visit_id: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)
    raw_original: dict[str, Any] = Field(default_factory=dict)
    raw_text: str = ""
    report_rows: dict[str, Any] = Field(default_factory=dict)
    fact_ids: dict[str, list[str]] = Field(default_factory=dict)
    terminology_terms: list[dict[str, Any]] = Field(default_factory=list)
    overlay: OverlayPayload = Field(default_factory=OverlayPayload)
    warnings: list[str] = Field(default_factory=list)
    error: str = ""


class DecisionPlanLearned(BaseModel):
    raw_term: str
    normalized_term: str
    match_key: str
    term_type: str
    concept_id: str | None = None
    decision: str
    terminology_version: str
    reviewer: str
    source_review_id: int
    source_mapping_id: int
    comment_text: str = ""


class DecisionPlanDecision(BaseModel):
    review_id: int
    mapping_id: int
    review_status: str
    reviewer: str
    selected_concept_id: str | None = None
    selected_terminology_version: str
    comment_text: str = ""
    mapping_concept_id: str | None = None
    mapping_decision: str
    learned: DecisionPlanLearned


class InternalDecisionPlanResponse(BaseModel):
    contract_version: int
    status: str
    decision: DecisionPlanDecision
    warnings: list[str] = Field(default_factory=list)


class CatalogConceptCode(BaseModel):
    system: str
    code: str
    version: str = ""
    equivalence: str = "related"
    preferred: bool = False


class CatalogDescription(BaseModel):
    description_id: str
    term: str
    normalized_term: str
    description_type: str = "synonym"
    language: str = "zh-CN"
    source: str = "local"
    status: str = "active"


class CatalogConcept(BaseModel):
    concept_id: str
    term_type: str
    preferred_name: str
    definition_text: str = ""
    concept_codes: list[CatalogConceptCode] = Field(default_factory=list)
    descriptions: list[CatalogDescription] = Field(default_factory=list)


class CatalogRule(BaseModel):
    rule_id: str
    term_type: str | None = None
    pattern_text: str
    replacement_text: str = ""


class InternalCatalogResponse(BaseModel):
    contract_version: int
    version: str
    system_versions: dict[str, str] = Field(default_factory=dict)
    concepts: list[CatalogConcept] = Field(default_factory=list)
    rules: list[CatalogRule] = Field(default_factory=list)
