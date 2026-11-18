"""Service-token authentication for the internal Java backend API."""

import secrets

from fastapi import Header, HTTPException

from config.settings import get_env


def require_internal_token(authorization: str | None = Header(default=None)):
    """Require ``Authorization: Bearer <MEDICAL_INTERNAL_SERVICE_TOKEN>``.

    The internal token is deliberately separate from the public ``X-API-Key``:
    machine clients use the public key, while only the Java management backend
    may call ``/internal/v1/*``.
    """
    expected = str(get_env("MEDICAL_INTERNAL_SERVICE_TOKEN", "") or "")
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="internal service token is not configured",
        )
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(
            status_code=401,
            detail="invalid or missing internal service token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not secrets.compare_digest(token.strip(), expected):
        raise HTTPException(
            status_code=401,
            detail="invalid or missing internal service token",
            headers={"WWW-Authenticate": "Bearer"},
        )
