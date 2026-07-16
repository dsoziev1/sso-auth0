#!/usr/bin/env python3
"""Cloud LLM transport (DeepSeek, OpenAI-compatible).

Thin httpx client: send `messages`, return the assistant text + token usage.
Supports response_format={"type":"json_object"} for strict JSON output (used by
the advisor). Ported/trimmed from deepseek-cli-day20/llm_client.py.

  base_url: https://api.deepseek.com   endpoint: /chat/completions
  default model: deepseek-chat
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

import httpx

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass

logger = logging.getLogger("deepseek.llm")


def _ensure_logging() -> None:
    if logger.handlers:
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [llm] %(message)s", "%H:%M:%S"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def _dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


@dataclass
class ChatResult:
    content: str
    usage: dict = field(default_factory=dict)


class LLMError(Exception):
    """Readable LLM error (no key, network, non-2xx)."""


class LLMClient:
    """Transport to DeepSeek. Reusable and thread-safe (httpx connection pool)."""

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.deepseek.com",
        model: str = "deepseek-chat",
        timeout: float = 60.0,
        log_bodies: bool | None = None,
    ) -> None:
        if not api_key:
            raise LLMError("DEEPSEEK_API_KEY is not set (see .env.example).")
        self._api_key = api_key
        self.model = model
        if log_bodies is None:
            log_bodies = os.environ.get("DEEPSEEK_LOG_BODIES", "1") != "0"
        self._log_bodies = log_bodies
        if log_bodies:
            _ensure_logging()
        self._client = httpx.Client(
            base_url=base_url,
            timeout=timeout,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
        )

    @classmethod
    def from_env(cls) -> "LLMClient":
        return cls(
            api_key=os.environ.get("DEEPSEEK_API_KEY", ""),
            base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            model=os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
        )

    def chat(
        self,
        messages: list[dict],
        model: str | None = None,
        temperature: float = 0.4,
        json_mode: bool = False,
    ) -> ChatResult:
        body = {
            "model": model or self.model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if self._log_bodies:
            logger.info("→ POST %s/chat/completions\n%s", self._client.base_url, _dump(body))
        try:
            resp = self._client.post("/chat/completions", json=body)
            resp.raise_for_status()
        except httpx.HTTPStatusError as e:
            if self._log_bodies:
                logger.info("← HTTP %s (error)\n%s", e.response.status_code,
                            e.response.text or "(empty)")
            raise LLMError(
                f"DeepSeek returned HTTP {e.response.status_code}: {_safe_error(e.response)}"
            ) from e
        except httpx.HTTPError as e:
            raise LLMError(f"Network error calling DeepSeek: {e}") from e

        try:
            data = resp.json()
            message = data["choices"][0]["message"]
        except (ValueError, KeyError, IndexError) as e:
            raise LLMError(f"Unexpected DeepSeek response format: {e}") from e
        if self._log_bodies:
            logger.info("← HTTP %s\n%s", resp.status_code, _dump(data))
        return ChatResult(content=message.get("content") or "", usage=data.get("usage", {}))

    def close(self) -> None:
        self._client.close()


def _safe_error(response: httpx.Response) -> str:
    try:
        data = response.json()
        if isinstance(data, dict) and "error" in data:
            err = data["error"]
            return err.get("message", str(err)) if isinstance(err, dict) else str(err)
        return str(data)
    except ValueError:
        return response.text[:300] or "(empty)"
