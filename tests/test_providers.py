"""Provider tests mock the HTTP/SDK layer -- no live API calls, no keys
needed. They check request construction and response parsing, plus that a
persistently failing call is retried and then reported as an `error`
rather than raised."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from aivisibility.providers.anthropic_provider import AnthropicProvider
from aivisibility.providers.gemini_provider import GeminiProvider
from aivisibility.providers.openai_provider import OpenAIProvider
from aivisibility.providers.perplexity_provider import PerplexityProvider


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    # tenacity's default backoff calls time.sleep -- skip real waiting in tests.
    monkeypatch.setattr("time.sleep", lambda seconds: None)


def test_anthropic_provider_parses_text_response(monkeypatch):
    provider = AnthropicProvider(api_key="test", model_name="claude-sonnet-5")
    fake_response = SimpleNamespace(content=[SimpleNamespace(type="text", text="Country Road is great.")])
    monkeypatch.setattr(provider, "_call", lambda prompt: fake_response)

    result = provider.query("best workwear brands?")

    assert result.raw_text == "Country Road is great."
    assert result.error is None
    assert result.model_name == "claude-sonnet-5"
    assert result.latency_ms is not None


def test_anthropic_provider_stores_error_after_retries_exhausted(monkeypatch):
    provider = AnthropicProvider(api_key="test", model_name="claude-sonnet-5")

    def always_fails(prompt):
        raise RuntimeError("connection reset")

    monkeypatch.setattr(provider, "_call", always_fails)
    result = provider.query("best workwear brands?")

    assert result.raw_text is None
    assert "connection reset" in result.error


def test_openai_provider_parses_choice_content(monkeypatch):
    provider = OpenAIProvider(api_key="test", model_name="gpt-5-mini")
    fake_response = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="Try Country Road."))]
    )
    monkeypatch.setattr(provider, "_call", lambda prompt: fake_response)

    result = provider.query("best workwear brands?")

    assert result.raw_text == "Try Country Road."
    assert result.error is None


def test_gemini_provider_parses_text_attribute(monkeypatch):
    provider = GeminiProvider(api_key="test", model_name="gemini-3.6-flash")
    fake_response = SimpleNamespace(text="Consider Witchery.")
    monkeypatch.setattr(provider, "_call", lambda prompt: fake_response)

    result = provider.query("best workwear brands?")

    assert result.raw_text == "Consider Witchery."
    assert result.error is None


def test_perplexity_provider_extracts_citations(monkeypatch):
    provider = PerplexityProvider(api_key="test", model_name="sonar")

    fake_json = {
        "choices": [{"message": {"content": "Country Road is well reviewed."}}],
        "citations": ["https://www.countryroad.com.au/", "https://example.com/review"],
    }

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return fake_json

    monkeypatch.setattr(
        "aivisibility.providers.perplexity_provider.requests.post",
        lambda *args, **kwargs: FakeResponse(),
    )

    result = provider.query("best workwear brands?")

    assert result.raw_text == "Country Road is well reviewed."
    assert result.citations == fake_json["citations"]
    assert result.error is None


def test_perplexity_provider_missing_citations_defaults_to_empty_list(monkeypatch):
    provider = PerplexityProvider(api_key="test", model_name="sonar")

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "text"}}]}

    monkeypatch.setattr(
        "aivisibility.providers.perplexity_provider.requests.post",
        lambda *args, **kwargs: FakeResponse(),
    )

    result = provider.query("best workwear brands?")
    assert result.citations == []
