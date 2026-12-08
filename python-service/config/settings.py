"""Central project configuration.

All environment-backed values live here. Precedence is:

    real environment variable > ./.env > field default
"""

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "config"
MANUAL_CONFIG_DIR = CONFIG_DIR / "manual"
ENV_FILE = PROJECT_ROOT / ".env"

DEFAULT_ARCHIVE_RETENTION_DAYS = 7


class Settings(BaseSettings):
    """Typed view of the project's environment settings."""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # LLM
    siliconflow_api_key: str = ""
    siliconflow_base_url: str = "https://api.siliconflow.cn/v1"
    siliconflow_model: str = "Qwen/Qwen3.6-35B-A3B"
    siliconflow_timeout_seconds: str = "180"

    # MySQL
    medical_db_host: str = "localhost"
    medical_db_port: str = "3306"
    medical_db_user: str = "root"
    medical_db_password: str = "root"
    # Runtime DDL is a dev-only convenience; production must run Alembic.
    medical_db_auto_migrate: str | None = None

    # ICD-11
    icd_api_base_url: str = "http://localhost:8000"
    icd_api_release_id: str = "2026-01"
    icd_api_linearization: str = "mms"
    icd_api_language: str = "zh"
    icd_api_timeout_seconds: str = "4"
    icd_api_enabled: str = "true"

    # OCR / extraction
    tesseract_cmd: str | None = None
    medical_extract_mode: str = "accurate"

    # Archives / BP LLM
    medical_archive_retention_days: str | None = None
    medical_bp_llm: str | None = None
    medical_bp_llm_max_pages: str | None = None
    medical_bp_llm_max_tokens: str | None = None
    medical_bp_llm_disable_thinking: str | None = None
    medical_bp_llm_cache: str | None = None

    # FastAPI
    medical_api_host: str = "127.0.0.1"
    medical_api_port: str = "8080"
    medical_api_public_base_url: str | None = None
    medical_api_key: str = ""
    medical_api_cors_origins: str = "*"
    medical_api_max_upload_mb: str = "50"
    medical_api_max_batch_files: str = "20"
    medical_api_version: str = "1.0.0"

    # Internal service API (Java management backend -> Python extraction)
    medical_internal_service_token: str = ""
    medical_stateless: str = "1"
    medical_contract_version: str = "1"


@lru_cache(maxsize=1)
def get_settings():
    return Settings()


def reload_settings():
    """Clear the cached Settings (useful after changing .env in-process)."""
    get_settings.cache_clear()
    return get_settings()


def get_env(name, default=None):
    """Read a setting, preserving the old get_env() contract.

    A real environment variable wins; otherwise the cached pydantic-settings
    object supplies the .env value or the field default.
    """
    direct = os.getenv(name)
    if direct not in (None, ""):
        return direct
    value = getattr(get_settings(), name.lower(), None)
    return value if value not in (None, "") else default


def _env_flag(name, default=False):
    raw = get_env(name)
    if raw is None:
        return default
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name, default, minimum=None):
    raw = get_env(name)
    if raw is None:
        return default
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return default
    if minimum is not None and value < minimum:
        return default
    return value


def stateless_mode():
    """Whether Python must leave clinical writes to the Java backend.

    Defaults to true (``MEDICAL_STATELESS=1``). The public API rejects
    ``save_db=true`` in this mode; the legacy CLI writer is unaffected because
    it is an explicit operator action.
    """
    return _env_flag("MEDICAL_STATELESS", True)


def db_auto_migrate_enabled():
    """Whether MySQLClient may create/alter tables at runtime.

    Off by default. Production schema changes must go through Alembic; turn
    this on only for local development or a throwaway database.
    """
    return _env_flag("MEDICAL_DB_AUTO_MIGRATE", False)


def archive_retention_days():
    """How many days to keep the full-text/JSON archive.

    Returns ``None`` when the configured value is not an integer. Callers must
    treat that as "keep everything" — a typo must never shorten retention.
    """
    raw = get_env("MEDICAL_ARCHIVE_RETENTION_DAYS")
    if raw is None:
        return DEFAULT_ARCHIVE_RETENTION_DAYS
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def bp_llm_enabled(cli_flag=None):
    """Whether the BP LLM assist is enabled (on by default)."""
    if cli_flag is not None:
        return bool(cli_flag)
    return _env_flag("MEDICAL_BP_LLM", True)


def bp_llm_max_pages():
    raw = get_env("MEDICAL_BP_LLM_MAX_PAGES")
    if raw is None:
        return 3
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return 3
    return value if value > 0 else 0


def bp_llm_max_tokens():
    return _env_int("MEDICAL_BP_LLM_MAX_TOKENS", 8192, minimum=256)


def bp_llm_disable_thinking():
    return _env_flag("MEDICAL_BP_LLM_DISABLE_THINKING", False)


def bp_llm_cache_enabled():
    return _env_flag("MEDICAL_BP_LLM_CACHE", True)


def require_env(name, hint=""):
    """Read a setting that has no safe fallback, e.g. an API key."""
    value = get_env(name)
    if value:
        return value
    raise RuntimeError(
        f"未配置 {name}。请二选一：\n"
        f"  1. 在项目根目录创建 .env 文件，写入一行：{name}=<值>\n"
        f"     （.env 已在 .gitignore 中，不会被提交）\n"
        f"  2. 设置环境变量：$env:{name}='<值>'（PowerShell）\n"
        + (f"{hint}\n" if hint else "")
    )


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
