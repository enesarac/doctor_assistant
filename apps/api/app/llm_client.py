from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any


class LlmConfigurationError(RuntimeError):
    pass


class LlmRequestError(RuntimeError):
    pass


def llm_configured() -> bool:
    return bool(os.getenv("LLM_BASE_URL") and os.getenv("LLM_MODEL"))


def chat_completion(messages: list[dict[str, str]]) -> str:
    base_url = os.getenv("LLM_BASE_URL", "").rstrip("/")
    model = os.getenv("LLM_MODEL", "")
    if not base_url or not model:
        raise LlmConfigurationError("LLM_BASE_URL ve LLM_MODEL tanımlı değil.")

    timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "45"))
    max_tokens = int(os.getenv("LLM_MAX_OUTPUT_TOKENS", "500"))
    api_key = os.getenv("LLM_API_KEY", "")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "KlinikRiskAsistani/1.0",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": max_tokens,
    }
    request = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")[:500]
        detail = f"LLM servisi hata döndü: {exc.code}"
        if error_body:
            detail = f"{detail} - {error_body}"
        raise LlmRequestError(detail) from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise LlmRequestError(f"LLM servisine ulaşılamadı: {exc}") from exc

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LlmRequestError("LLM yanıt formatı beklenen yapıda değil.") from exc
    return _strip_hidden_reasoning(str(content)).strip()


def _strip_hidden_reasoning(content: str) -> str:
    cleaned = re.sub(r"<think>.*?</think>", "", content, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<think>.*", "", cleaned, flags=re.IGNORECASE | re.DOTALL)
    return cleaned
