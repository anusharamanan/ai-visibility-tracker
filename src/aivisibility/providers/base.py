"""Common interface every AI provider module implements."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class ProviderResponse:
    raw_text: str | None
    citations: list[str] = field(default_factory=list)
    model_name: str = ""
    latency_ms: int | None = None
    error: str | None = None


class Provider(Protocol):
    name: str
    model_name: str

    def query(self, prompt: str) -> ProviderResponse: ...
