"""Common LLM interface + providers (Ollama default, Anthropic optional, 'none'). Credentials stay in the backend."""
from __future__ import annotations

import logging
from typing import Any, Protocol

import httpx

from ..config import Settings

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


class LLMClient(Protocol):
    provider: str
    model: str
    def health(self) -> dict[str, Any]: ...
    def generate(self, system: str, prompt: str, max_tokens: int = 700) -> str: ...


class NoLLM:
    provider, model = "none", "none"
    def health(self) -> dict[str, Any]:
        return {"provider": "none", "configured": False, "reachable": False, "model_available": False,
                "message": "LLM disabled (LLM_PROVIDER=none). Answers use deterministic extractive mode."}
    def generate(self, system: str, prompt: str, max_tokens: int = 700) -> str:
        raise LLMError("LLM disabled")


class OllamaClient:
    provider = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float):
        self.base_url, self.model, self.timeout = base_url.rstrip("/"), model, timeout

    def health(self) -> dict[str, Any]:
        h: dict[str, Any] = {"provider": "ollama", "base_url": self.base_url, "model": self.model, "configured": True,
                             "reachable": False, "model_available": False, "installed_models": []}
        try:
            r = httpx.get(f"{self.base_url}/api/tags", timeout=3.0)
            r.raise_for_status()
            names = [m.get("name", "") for m in r.json().get("models", [])]
            h.update(reachable=True, installed_models=names,
                     model_available=any(n == self.model or n.split(":")[0] == self.model.split(":")[0] and ":" not in self.model for n in names))
            h["message"] = "Ollama reachable." if h["model_available"] else f"Ollama reachable but model '{self.model}' is not installed (run: ollama pull {self.model})."
        except Exception as e:  # noqa: BLE001
            h["message"] = f"Ollama not reachable at {self.base_url} ({type(e).__name__}). Start it with 'ollama serve'."
        return h

    def generate(self, system: str, prompt: str, max_tokens: int = 700) -> str:
        try:
            r = httpx.post(f"{self.base_url}/api/chat", timeout=self.timeout, json={
                "model": self.model, "stream": False, "options": {"temperature": 0.1, "num_predict": max_tokens},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
            r.raise_for_status()
            return r.json()["message"]["content"].strip()
        except Exception as e:  # noqa: BLE001
            raise LLMError(f"Ollama request failed: {type(e).__name__}: {e}") from e


class AnthropicClient:
    provider = "anthropic"

    def __init__(self, api_key: str, model: str, timeout: float):
        self.api_key, self.model, self.timeout = api_key, model, timeout

    def health(self) -> dict[str, Any]:
        ok = bool(self.api_key)
        return {"provider": "anthropic", "model": self.model, "configured": ok, "reachable": ok, "model_available": ok,
                "message": "API key present (not validated until first request)." if ok else "ANTHROPIC_API_KEY is not set in the backend environment."}

    def generate(self, system: str, prompt: str, max_tokens: int = 700) -> str:
        if not self.api_key:
            raise LLMError("ANTHROPIC_API_KEY not set")
        try:
            r = httpx.post("https://api.anthropic.com/v1/messages", timeout=self.timeout,
                           headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                           json={"model": self.model, "max_tokens": max_tokens, "temperature": 0.1, "system": system,
                                 "messages": [{"role": "user", "content": prompt}]})
            r.raise_for_status()
            return "".join(b.get("text", "") for b in r.json()["content"]).strip()
        except Exception as e:  # noqa: BLE001
            raise LLMError(f"Anthropic request failed: {type(e).__name__}") from e


def make_llm(s: Settings) -> LLMClient:
    if s.llm_provider == "ollama":
        return OllamaClient(s.ollama_base_url, s.ollama_model, s.llm_timeout_s)
    if s.llm_provider == "anthropic":
        return AnthropicClient(s.anthropic_api_key, s.anthropic_model, s.llm_timeout_s)
    return NoLLM()
