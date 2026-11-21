"""Gọi LLM qua OpenRouter, luôn trả JSON. Key 1 lỗi thì dùng key 2."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
URL = "https://openrouter.ai/api/v1/chat/completions"


class LLMError(RuntimeError):
    pass


def chat_json(system: str, user: str, max_tokens: int = 1500, temperature: float = 0.0) -> dict:
    keys = [k for k in (os.getenv("OPENROUTER_API_KEY"), os.getenv("OPENROUTER_API_KEY_2")) if k]
    if not keys:
        raise LLMError("Thiếu OPENROUTER_API_KEY trong .env")
    model = os.getenv("OPENROUTER_MODEL") or "openai/gpt-4o-mini"
    errs = []
    for key in keys:
        for attempt in range(2):
            try:
                r = httpx.post(URL, timeout=60, headers={"Authorization": f"Bearer {key}"}, json={
                    "model": model, "temperature": temperature, "max_tokens": max_tokens,
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
                if r.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                    time.sleep(1.5)
                    continue
                if r.status_code >= 400:
                    errs.append(f"HTTP {r.status_code}")
                    break
                text = r.json()["choices"][0]["message"]["content"] or ""
                try:
                    return json.loads(text)
                except ValueError:
                    m = re.search(r"\{.*\}", text, re.S)
                    if m:
                        return json.loads(m.group(0))
                    raise
            except (httpx.HTTPError, KeyError, ValueError) as e:
                errs.append(type(e).__name__)
                if attempt == 0:
                    continue
                break
    raise LLMError("LLM lỗi: " + "; ".join(errs))
