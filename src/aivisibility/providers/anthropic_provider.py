from __future__ import annotations

import time

import anthropic
from tenacity import retry, stop_after_attempt, wait_exponential

from .base import ProviderResponse

MAX_TOKENS = 800


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, model_name: str):
        self.model_name = model_name
        self._client = anthropic.Anthropic(api_key=api_key)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    def _call(self, prompt: str):
        return self._client.messages.create(
            model=self.model_name,
            max_tokens=MAX_TOKENS,
            messages=[{"role": "user", "content": prompt}],
        )

    def query(self, prompt: str) -> ProviderResponse:
        start = time.perf_counter()
        try:
            response = self._call(prompt)
            text = "".join(block.text for block in response.content if block.type == "text")
            return ProviderResponse(
                raw_text=text,
                citations=[],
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
