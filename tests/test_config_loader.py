import pytest

from aivisibility.config_loader import (
    ConfigError,
    get_active_providers,
    load_brands,
    load_prompts,
    skipped_providers,
)


def test_load_brands_combines_owned_and_competitors():
    brands = load_brands()
    owned = [b for b in brands if b.brand_type == "owned"]
    competitors = [b for b in brands if b.brand_type == "competitor"]

    assert {b.name for b in owned} == {
        "Country Road",
        "Witchery",
        "Trenery",
        "Mimco",
        "Politix",
    }
    assert len(competitors) >= 5
    assert all(b.domain for b in brands)
    assert all(b.aliases for b in brands)


def test_load_brands_is_idempotent():
    assert load_brands() == load_brands()


def test_load_brands_rejects_duplicate_names(tmp_path):
    (tmp_path / "brands.yaml").write_text(
        "brands:\n  - name: Country Road\n    domain: countryroad.com.au\n"
    )
    (tmp_path / "competitors.yaml").write_text(
        "brands:\n  - name: Country Road\n    domain: cue.cc\n"
    )
    with pytest.raises(ConfigError, match="duplicate brand name"):
        load_brands(config_dir=tmp_path)


def test_load_prompts_rejects_duplicate_keys(tmp_path):
    (tmp_path / "prompts.yaml").write_text(
        "prompts:\n"
        "  - prompt_key: a\n    category: general_discovery\n    text: hi\n"
        "  - prompt_key: a\n    category: general_discovery\n    text: bye\n"
    )
    with pytest.raises(ConfigError, match="duplicate prompt_key"):
        load_prompts(config_dir=tmp_path)


def test_load_prompts_from_real_config():
    prompts = load_prompts()
    assert len(prompts) >= 8
    assert len({p.prompt_key for p in prompts}) == len(prompts)


def test_get_active_providers_skips_missing_keys():
    env = {"ANTHROPIC_API_KEY": "sk-ant-test"}
    active = get_active_providers(env)
    assert active == {"anthropic": "claude-sonnet-5"}
    assert set(skipped_providers(env)) == {"openai", "gemini", "perplexity"}


def test_get_active_providers_uses_explicit_model_override():
    env = {"ANTHROPIC_API_KEY": "sk-ant-test", "ANTHROPIC_MODEL": "claude-opus-4-8"}
    assert get_active_providers(env) == {"anthropic": "claude-opus-4-8"}


def test_get_active_providers_requires_model_for_openai_and_gemini():
    with pytest.raises(ConfigError, match="OPENAI_MODEL"):
        get_active_providers({"OPENAI_API_KEY": "sk-test"})

    with pytest.raises(ConfigError, match="GEMINI_MODEL"):
        get_active_providers({"GEMINI_API_KEY": "test"})


def test_get_active_providers_defaults_perplexity_model():
    active = get_active_providers({"PERPLEXITY_API_KEY": "pplx-test"})
    assert active == {"perplexity": "sonar"}
