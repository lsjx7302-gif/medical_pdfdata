"""FastAPI entry point: upload PDFs for extraction and query stored results."""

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
from api.schemas import (
    BatchResponse,
    ExtractResponse,
    HealthResponse,
    PatientDetailResponse,
    PatientListResponse,
    VisitDetailResponse,
)
from core.settings import get_env

API_VERSION = "1.0.0"
MAX_UPLOAD_MB = int(get_env("MEDICAL_API_MAX_UPLOAD_MB", "50"))
MAX_BATCH_FILES = int(get_env("MEDICAL_API_MAX_BATCH_FILES", "20"))
MAX_UPLOAD_BYTES = max(1, MAX_UPLOAD_MB) * 1024 * 1024


@asynccontextmanager
async def lifespan(_app):
    if not get_env("MEDICAL_API_KEY"):
        print("[WARN] MEDICAL_API_KEY 未设置：API 当前未启用鉴权，请勿直接暴露到公网")
    yield


app = FastAPI(
    title="Medical PDF Extraction API",
    version=API_VERSION,
    description=(
        "医疗 PDF 病历结构化抽取与查询接口。抽取结果复用统一出口 report_rows，"
        "可通过 save_db=true 同步写入 MySQL。"
    ),
    lifespan=lifespan,
)

_origins = [
    item.strip()
    for item in get_env("MEDICAL_API_CORS_ORIGINS", "*").split(",")
    if item.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_api_key)])


def _save_pdf(upload, directory):
    name = Path(upload.filename or "upload.pdf").name
    if not name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="only PDF files are accepted")
    target = Path(directory) / name
    size = 0
    upload.file.seek(0)
    with target.open("wb") as handle:
        while True:
            chunk = upload.file.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_UPLOAD_BYTES:
                target.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=413,
                    detail=f"file exceeds {MAX_UPLOAD_MB} MB",
                )
            handle.write(chunk)
    if size == 0:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="empty file")
    with target.open("rb") as handle:
        if b"%PDF-" not in handle.read(1024):
            target.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail="file is not a PDF")
    return target


@app.get("/", include_in_schema=False)
def root():
    return {"service": "medical-pdf-extraction", "docs": "/docs"}


@app.get("/health", response_model=HealthResponse)
def health():
    return {
        "status": "ok",
        "service": "medical-pdf-extraction",
        "version": API_VERSION,
        "database": "not_checked",
        "icd_api": "not_checked",
    }


@app.get("/health/ready", response_model=HealthResponse)
def ready():
    status = service.check_ready()
    body = {
        "status": status.get("status", "degraded"),
        "service": "medical-pdf-extraction",
        "version": API_VERSION,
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
    save_db: bool = Query(True),
    include_raw: bool = Query(False),
    bp_llm: bool | None = Query(None),
    mode: str | None = Query(None),
):
    with tempfile.TemporaryDirectory(prefix="medical_api_") as tmp:
        path = _save_pdf(file, tmp)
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
    save_db: bool = Query(True),
    include_raw: bool = Query(False),
    bp_llm: bool | None = Query(None),
    mode: str | None = Query(None),
):
    if not files:
        raise HTTPException(status_code=400, detail="no files uploaded")
    if len(files) > MAX_BATCH_FILES:
        raise HTTPException(
            status_code=413,
            detail=f"at most {MAX_BATCH_FILES} files per batch",
        )
    with tempfile.TemporaryDirectory(prefix="medical_api_batch_") as tmp:
        paths = []
        for index, upload in enumerate(files):
            subdir = Path(tmp) / f"{index:03d}"
            subdir.mkdir(parents=True, exist_ok=True)
            paths.append(_save_pdf(upload, subdir))
        result = service.process_batch(
            paths,
            save_db=save_db,
            include_raw=include_raw,
            bp_llm=bp_llm,
            mode=mode,
        )
    return result


@router.get("/patients", response_model=PatientListResponse)
def patients(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    return jsonable_encoder(service.list_patients(limit=limit, offset=offset))


@router.get("/patients/{patient_id}", response_model=PatientDetailResponse)
def patient_detail(patient_id: str):
    result = service.get_patient(patient_id)
    if result is None:
        raise HTTPException(status_code=404, detail="patient not found")
    return jsonable_encoder(result)


@router.get("/visits/{visit_id}", response_model=VisitDetailResponse)
def visit_detail(visit_id: str):
    result = service.get_visit(visit_id)
    if result is None:
        raise HTTPException(status_code=404, detail="visit not found")
    return jsonable_encoder(result)


app.include_router(router)


if __name__ == "__main__":
    uvicorn.run(
        "api.main:app",
        host=get_env("MEDICAL_API_HOST", "127.0.0.1"),
        port=int(get_env("MEDICAL_API_PORT", "8080")),
    )
