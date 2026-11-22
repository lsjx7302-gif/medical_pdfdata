"""FastAPI entry point: upload PDFs for extraction.

The deployed architecture makes the Java management backend the sole writer of
clinical tables, so extraction is stateless by default. The ``/api/v1`` query
endpoints are legacy and will be removed once the frontend moves to Java.
"""

import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import APIRouter, Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api import service
from api.auth import require_api_key
from api.internal import router as internal_router
from api.uploads import save_upload_pdf
from config.settings import load_api_config, stateless_mode
from api.schemas import (
    BatchResponse,
    ExtractResponse,
    HealthResponse,
    PatientDetailResponse,
    PatientListResponse,
    VisitDetailResponse,
)

CONFIG = load_api_config()


@asynccontextmanager
async def lifespan(_app):
    if not CONFIG.api_key:
        print("[WARN] MEDICAL_API_KEY 未设置：API 当前未启用鉴权，请勿直接暴露到公网")
    yield


app = FastAPI(
    title="Medical PDF Extraction API",
    version=CONFIG.version,
    description=(
        "医疗 PDF 病历结构化抽取接口。抽取结果复用统一出口 report_rows，"
        "默认只返回结果、不写数据库（临床表由 Java 管理后端写入）。"
    ),
    servers=[{"url": CONFIG.public_base_url}],
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(CONFIG.cors_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_api_key)])


def _reject_legacy_db_write(save_db: bool) -> None:
    """Refuse writes while Python is stateless (the default)."""
    if save_db and stateless_mode():
        raise HTTPException(
            status_code=400,
            detail=(
                "save_db 已停用：当前为 stateless 模式（MEDICAL_STATELESS=1），"
                "临床表由 Java 管理后端写入。"
                "如确需旧单体模式，请设置 MEDICAL_STATELESS=0。"
            ),
        )


@app.get("/", include_in_schema=False)
def root():
    return {
        "service": "medical-pdf-extraction",
        "version": CONFIG.version,
        "base_url": CONFIG.public_base_url,
        "docs": "/docs",
    }


@app.get("/health", response_model=HealthResponse)
def health():
    return {
        "status": "ok",
        "service": "medical-pdf-extraction",
        "version": CONFIG.version,
        "database": "not_checked",
        "icd_api": "not_checked",
    }


@app.get("/health/ready", response_model=HealthResponse)
def ready():
    status = service.check_ready()
    body = {
        "status": status.get("status", "degraded"),
        "service": "medical-pdf-extraction",
        "version": CONFIG.version,
        "database": status.get("database", "unknown"),
        "icd_api": status.get("icd_api", "unknown"),
        "error": status.get("error", ""),
    }
    return JSONResponse(
        status_code=200 if body["database"] == "ok" else 503,
        content=jsonable_encoder(body),
    )


@router.post("/extract", response_model=ExtractResponse)
def extract(
    file: UploadFile = File(...),
    save_db: bool = Query(False, description="写入 MySQL；stateless 模式下会被拒绝"),
    include_raw: bool = Query(False),
    bp_llm: bool | None = Query(None),
    mode: str | None = Query(None),
):
    _reject_legacy_db_write(save_db)
    with tempfile.TemporaryDirectory(prefix="medical_api_") as tmp:
        path = save_upload_pdf(
            file, tmp, CONFIG.max_upload_bytes, CONFIG.max_upload_mb
        )
        try:
            result = service.process_pdf(
                path,
                save_db=save_db,
                include_raw=include_raw,
                bp_llm=bp_llm,
                mode=mode,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
    if result.get("status") != "success":
        raise HTTPException(status_code=422, detail=result)
    return result


@router.post("/extract/batch", response_model=BatchResponse)
def extract_batch(
    files: list[UploadFile] = File(...),
    save_db: bool = Query(False, description="写入 MySQL；stateless 模式下会被拒绝"),
    include_raw: bool = Query(False),
    bp_llm: bool | None = Query(None),
    mode: str | None = Query(None),
):
    _reject_legacy_db_write(save_db)
    if not files:
        raise HTTPException(status_code=400, detail="no files uploaded")
    if len(files) > CONFIG.max_batch_files:
        raise HTTPException(
            status_code=413,
            detail=f"at most {CONFIG.max_batch_files} files per batch",
        )
    with tempfile.TemporaryDirectory(prefix="medical_api_batch_") as tmp:
        paths = []
        for index, upload in enumerate(files):
            subdir = Path(tmp) / f"{index:03d}"
            subdir.mkdir(parents=True, exist_ok=True)
            paths.append(
                save_upload_pdf(
                    upload, subdir, CONFIG.max_upload_bytes, CONFIG.max_upload_mb
                )
            )
        result = service.process_batch(
            paths,
            save_db=save_db,
            include_raw=include_raw,
            bp_llm=bp_llm,
            mode=mode,
        )
    return result


@router.get(
    "/patients",
    response_model=PatientListResponse,
    deprecated=True,
    summary="[已废弃] 患者列表；请改用 Java 管理后端 /api/v1/patients",
)
def patients(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    return jsonable_encoder(service.list_patients(limit=limit, offset=offset))


@router.get(
    "/patients/{patient_id}",
    response_model=PatientDetailResponse,
    deprecated=True,
    summary="[已废弃] 患者详情；请改用 Java 管理后端",
)
def patient_detail(patient_id: str):
    result = service.get_patient(patient_id)
    if result is None:
        raise HTTPException(status_code=404, detail="patient not found")
    return jsonable_encoder(result)


@router.get(
    "/visits/{visit_id}",
    response_model=VisitDetailResponse,
    deprecated=True,
    summary="[已废弃] 住院详情；请改用 Java 管理后端 /api/v1/visits",
)
def visit_detail(visit_id: str):
    result = service.get_visit(visit_id)
    if result is None:
        raise HTTPException(status_code=404, detail="visit not found")
    return jsonable_encoder(result)


app.include_router(router)
app.include_router(internal_router)


if __name__ == "__main__":
    uvicorn.run(
        "api.main:app",
        host=CONFIG.host,
        port=CONFIG.port,
    )
