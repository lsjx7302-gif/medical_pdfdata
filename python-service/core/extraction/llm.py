import requests

from config.settings import get_env, require_env


BASE_URL = get_env("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1").rstrip("/")
MODEL = get_env("SILICONFLOW_MODEL", "Qwen/Qwen3.6-35B-A3B")
TIMEOUT = int(get_env("SILICONFLOW_TIMEOUT_SECONDS", "180"))


def ask_siliconflow(
    prompt,
    *,
    max_tokens=None,
    model=None,
    temperature=None,
    timeout=None,
    enable_thinking=None,
):
    """Call SiliconFlow's OpenAI-compatible chat completions endpoint.

    The no-kwargs call keeps the historical payload (the rules/chunk path and
    its mocks depend on it). The dynamic-BP assist passes its own budget and
    temperature so a reasoning model has room to finish its JSON.
    """

    # Resolved per call rather than at import time: the key has no safe default,
    # and importing this module must not fail on machines that never call the LLM.
    api_key = require_env(
        "SILICONFLOW_API_KEY",
        "申请地址：https://cloud.siliconflow.cn/account/ak",
    )

    base_url = get_env("SILICONFLOW_BASE_URL", BASE_URL).rstrip("/")
    url = f"{base_url}/chat/completions"
    model_name = model or get_env("SILICONFLOW_MODEL", MODEL)
    request_timeout = timeout
    if request_timeout is None:
        try:
            request_timeout = int(get_env("SILICONFLOW_TIMEOUT_SECONDS", str(TIMEOUT)))
        except (TypeError, ValueError):
            request_timeout = TIMEOUT

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": model_name,
        "messages": [
            {"role": "user", "content": prompt},
        ],
        "stream": False,
        "temperature": 0.2 if temperature is None else temperature,
        "max_tokens": 4096 if max_tokens is None else max_tokens,
    }
    if enable_thinking is not None:
        payload["enable_thinking"] = enable_thinking

    r = requests.post(url, json=payload, headers=headers, timeout=request_timeout)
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
