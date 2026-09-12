import requests

from core.settings import get_env, require_env


BASE_URL = get_env("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1").rstrip("/")
MODEL = get_env("SILICONFLOW_MODEL", "Qwen/Qwen3.6-35B-A3B")
TIMEOUT = int(get_env("SILICONFLOW_TIMEOUT_SECONDS", "180"))


def ask_siliconflow(prompt):
    """Call SiliconFlow's OpenAI-compatible chat completions endpoint."""

    # Resolved per call rather than at import time: the key has no safe default,
    # and importing this module must not fail on machines that never call the LLM.
    api_key = require_env(
        "SILICONFLOW_API_KEY",
        "申请地址：https://cloud.siliconflow.cn/account/ak",
    )

    url = f"{BASE_URL}/chat/completions"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": MODEL,
        "messages": [
            {"role": "user", "content": prompt},
        ],
        "stream": False,
        "temperature": 0.2,
        "max_tokens": 4096,
    }

    r = requests.post(url, json=payload, headers=headers, timeout=TIMEOUT)
    r.raise_for_status()

    return r.json()


def extract_llm_text(result):
    """Pull the answer text out of a chat-completions response."""
    if not isinstance(result, dict):
        return ""

    choices = result.get("choices") or []
    if choices and isinstance(choices[0], dict):
        message = choices[0].get("message") or {}
        return message.get("content", "")

    return (
        result.get("response")
        or result.get("text")
        or result.get("message")
        or ""
    )
