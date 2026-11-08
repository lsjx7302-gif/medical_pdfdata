"""Optional API-key authentication."""

import secrets

from fastapi import Header, HTTPException

from config.settings import load_api_config


def require_api_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")):
    """Require X-API-Key when MEDICAL_API_KEY is configured.

    If MEDICAL_API_KEY is unset the service stays open (development mode); the
    application logs a warning at startup.
    """
    expected = load_api_config().api_key
    if not expected:
        return
    if not x_api_key or not secrets.compare_digest(str(x_api_key), str(expected)):
        raise HTTPException(
            status_code=401,
            detail="invalid or missing API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )
