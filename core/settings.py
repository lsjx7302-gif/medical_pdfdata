"""Configuration entry point.

Secrets and machine-specific settings come from environment variables. For
local convenience a `.env` file in the project root is read first — it is
listed in .gitignore, so a key written there never reaches the repository.

Precedence: real environment variable > `.env` file > caller-supplied default.
"""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ENV_FILE = PROJECT_ROOT / ".env"

_loaded = False

DEFAULT_ARCHIVE_RETENTION_DAYS = 7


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


def _load_env_file():
    """Populate os.environ from ./.env once, without overriding real env vars."""
    global _loaded
    if _loaded:
        return
    _loaded = True
    if not _ENV_FILE.exists():
        return
    try:
        lines = _ENV_FILE.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        name = name.strip()
        value = value.strip().strip('"').strip("'")
        if name and name not in os.environ:
            os.environ[name] = value


def get_env(name, default=None):
    """Read a setting, consulting ./.env when the environment does not have it."""
    _load_env_file()
    value = os.getenv(name)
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


def bp_llm_enabled(cli_flag=None):
    """Whether the opt-in LLM BP assist is enabled.

    The CLI flag wins only when explicitly true; otherwise the environment
    variable decides. A false CLI value is treated as "not requested" so the
    environment can still turn the feature on.
    """
    if cli_flag is True:
        return True
    return _env_flag("MEDICAL_BP_LLM", False)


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
