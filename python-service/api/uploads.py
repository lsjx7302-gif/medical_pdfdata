"""Shared PDF upload validation for the public and internal APIs."""

from pathlib import Path

from fastapi import HTTPException


def save_upload_pdf(upload, directory, max_bytes, max_upload_mb):
    """Persist an uploaded PDF after extension, size and magic checks."""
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
            if size > max_bytes:
                target.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=413,
                    detail=f"file exceeds {max_upload_mb} MB",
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
