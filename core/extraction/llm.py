import os

import requests


BASE_URL = os.getenv("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1").rstrip("/")
API_KEY = os.getenv("SILICONFLOW_API_KEY", "")
MODEL = os.getenv("SILICONFLOW_MODEL", "Qwen/Qwen3.6-35B-A3B")
TIMEOUT = int(os.getenv("SILICONFLOW_TIMEOUT_SECONDS", "180"))


def ask_siliconflow(prompt):
    """Call SiliconFlow's OpenAI-compatible chat completions endpoint."""

    url = f"{BASE_URL}/chat/completions"

    headers = {
        "Authorization": f"Bearer {API_KEY}",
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
