"""Perplexity's chat-completions endpoint is OpenAI-compatible, but the
response includes a top-level `citations` array outside the standard
schema -- Perplexity is the only provider that returns real web citations,
so we use `requests` directly against the raw JSON rather than a typed SDK
response object, to guarantee we can read that field."""

from __future__ import annotations

import time

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from .base import ProviderResponse

API_URL = "https://api.perplexity.ai/chat/completions"
MAX_TOKENS = 800
TIMEOUT_SECONDS = 30


class PerplexityProvider:
    name = "perplexity"

    def __init__(self, api_key: str, model_name: str):
        self.model_name = model_name
        self._api_key = api_key

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    def _call(self, prompt: str) -> dict:
        response = requests.post(
            API_URL,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model_name,
                "max_tokens": MAX_TOKENS,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        return response.json()

    def query(self, prompt: str) -> ProviderResponse:
        start = time.perf_counter()
        try:
            data = self._call(prompt)
            text = data["choices"][0]["message"]["content"]
            citations = data.get("citations") or []
            return ProviderResponse(
                raw_text=text,
                citations=citations,
                model_name=self.model_name,
                latency_ms=int((time.perf_counter() - start) * 1000),
                error=None,
            )
        except Exception as exc:  # noqa: BLE001 -- provider errors get stored, not raised
            return ProviderResponse(
                raw_text=None,
                citations=[],
                model_name=self.model_name,
                latency_ms=int((time.perf_counter() - start) * 1000),
                error=str(exc),
            )
