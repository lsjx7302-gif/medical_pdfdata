"""Compatibility shim: configuration now lives in ``config/settings.py``.

New code should import from ``config.settings``. This module stays so existing
imports keep working.
"""

from config.settings import (  # noqa: F401
    CONFIG_DIR,
    DEFAULT_ARCHIVE_RETENTION_DAYS,
    ENV_FILE,
    MANUAL_CONFIG_DIR,
    PROJECT_ROOT,
    ApiConfig,
    Settings,
    archive_retention_days,
    bp_llm_cache_enabled,
    bp_llm_disable_thinking,
    bp_llm_enabled,
    bp_llm_max_pages,
    bp_llm_max_tokens,
    get_env,
    get_settings,
    load_api_config,
    reload_settings,
    require_env,
)
