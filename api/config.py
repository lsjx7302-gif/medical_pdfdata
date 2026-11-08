"""Centralized configuration for the FastAPI service.

All values come from environment variables or ./.env (see .env.example).
Reading is cheap and happens per call for values that may rotate at runtime
(the API key); host/port/limits are also read through this module so there is
one place to change them.
"""

from dataclasses import dataclass

from core.settings import get_env


@dataclass(frozen=True)
class ApiConfig:
    host: str
    port: int
    public_base_url: str
    api_key: str
    cors_origins: tuple[str, ...]
    max_upload_mb: int
    max_batch_files: int
    version: str

    @property
    def max_upload_bytes(self):
        return self.max_upload_mb * 1024 * 1024


def _int_env(name, default, minimum=1):
    try:
        value = int(str(get_env(name, default)).strip())
    except (TypeError, ValueError):
        return default
    return value if value >= minimum else default


def load_api_config():
    host = str(get_env("MEDICAL_API_HOST", "127.0.0.1")).strip() or "127.0.0.1"
    port = _int_env("MEDICAL_API_PORT", 8080, 1)
    display_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    public_base_url = str(
        get_env("MEDICAL_API_PUBLIC_BASE_URL", f"http://{display_host}:{port}")
    ).rstrip("/")
    origins_raw = get_env("MEDICAL_API_CORS_ORIGINS", "*") or "*"
    cors_origins = tuple(
        item.strip() for item in origins_raw.split(",") if item.strip()
    ) or ("*",)
    return ApiConfig(
        host=host,
        port=port,
        public_base_url=public_base_url,
        api_key=str(get_env("MEDICAL_API_KEY", "") or ""),
        cors_origins=cors_origins,
        max_upload_mb=_int_env("MEDICAL_API_MAX_UPLOAD_MB", 50, 1),
        max_batch_files=_int_env("MEDICAL_API_MAX_BATCH_FILES", 20, 1),
        version=str(get_env("MEDICAL_API_VERSION", "1.0.0")),
    )
