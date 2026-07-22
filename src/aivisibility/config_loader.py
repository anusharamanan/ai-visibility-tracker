"""Load and validate brands.yaml, competitors.yaml, and prompts.yaml, and
determine which AI providers are active based on which API keys are set."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"

PROVIDER_KEY_ENV = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "perplexity": "PERPLEXITY_API_KEY",
}

PROVIDER_MODEL_ENV = {
    "anthropic": "ANTHROPIC_MODEL",
    "openai": "OPENAI_MODEL",
    "gemini": "GEMINI_MODEL",
    "perplexity": "PERPLEXITY_MODEL",
}

# Only providers whose model names are stable enough to default safely.
# OpenAI and Gemini rotate their cheap-tier model names often enough that
# shipping a default risks silently pointing at a retired model.
PROVIDER_MODEL_DEFAULTS = {
    "anthropic": "claude-sonnet-5",
    "perplexity": "sonar",
}


class ConfigError(Exception):
    """Raised for invalid or missing configuration."""


@dataclass(frozen=True)
class Brand:
    name: str
    brand_type: str  # "owned" or "competitor"
    domain: str
    aliases: list[str]


@dataclass(frozen=True)
class Prompt:
    prompt_key: str
    category: str
    text: str


def _load_yaml(path: Path) -> dict:
    if not path.exists():
        raise ConfigError(f"missing config file: {path}")
    with path.open() as f:
        data = yaml.safe_load(f) or {}
    return data


def load_brands(config_dir: Path = CONFIG_DIR) -> list[Brand]:
    """Load owned brands (brands.yaml) and competitors (competitors.yaml)
    into one list, distinguished by brand_type."""
    brands: list[Brand] = []
    seen_names: set[str] = set()

    for filename, brand_type in (("brands.yaml", "owned"), ("competitors.yaml", "competitor")):
        data = _load_yaml(config_dir / filename)
        entries = data.get("brands") or []
        for entry in entries:
            name = entry.get("name")
            domain = entry.get("domain")
            aliases = entry.get("aliases") or []
            if not name or not domain:
                raise ConfigError(f"{filename}: brand entry missing name/domain: {entry}")
            if name in seen_names:
                raise ConfigError(f"duplicate brand name across brands.yaml/competitors.yaml: {name}")
            seen_names.add(name)
            brands.append(
                Brand(
                    name=name,
                    brand_type=brand_type,
                    domain=domain,
                    aliases=list(aliases) if aliases else [name],
                )
            )

    return brands


def load_prompts(config_dir: Path = CONFIG_DIR) -> list[Prompt]:
    data = _load_yaml(config_dir / "prompts.yaml")
    entries = data.get("prompts") or []
    prompts: list[Prompt] = []
    seen_keys: set[str] = set()

    for entry in entries:
        prompt_key = entry.get("prompt_key")
        category = entry.get("category")
        text = entry.get("text")
        if not prompt_key or not category or not text:
            raise ConfigError(f"prompts.yaml: prompt entry missing prompt_key/category/text: {entry}")
        if prompt_key in seen_keys:
            raise ConfigError(f"duplicate prompt_key in prompts.yaml: {prompt_key}")
        seen_keys.add(prompt_key)
        prompts.append(Prompt(prompt_key=prompt_key, category=category, text=text))

    return prompts


def get_active_providers(env: dict | None = None) -> dict[str, str]:
    """Return {provider_name: model_name} for every provider whose API key
    is set in the environment. A provider with no key simply isn't included
    -- callers should treat that as "skip this provider", not an error."""
    env = os.environ if env is None else env
    active: dict[str, str] = {}

    for provider, key_env in PROVIDER_KEY_ENV.items():
        api_key = env.get(key_env)
        if not api_key:
            continue

        model_env = PROVIDER_MODEL_ENV[provider]
        model_name = env.get(model_env) or PROVIDER_MODEL_DEFAULTS.get(provider)
        if not model_name:
            raise ConfigError(
                f"{key_env} is set but {model_env} is not. Model names for "
                f"{provider} rotate frequently -- check that provider's current "
                f"model list and set {model_env} in .env."
            )
        active[provider] = model_name

    return active


def skipped_providers(env: dict | None = None) -> list[str]:
    """Providers with no API key set in the environment -- these are
    skipped rather than failed when a run starts."""
    env = os.environ if env is None else env
    return [provider for provider, key_env in PROVIDER_KEY_ENV.items() if not env.get(key_env)]
