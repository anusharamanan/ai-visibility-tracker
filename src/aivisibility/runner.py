"""Orchestrates one full run: query every active provider with every
prompt, store responses, then run mention/citation/sentiment analysis."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from . import config_loader
from .analysis import citations as citations_analysis
from .analysis import mentions as mentions_analysis
from .analysis import sentiment as sentiment_analysis
from .providers import PROVIDER_CLASSES, ProviderResponse
from .storage import db, repository as repo

logger = logging.getLogger(__name__)


def run(db_path: Path | str | None = None, label: str | None = None) -> int:
    conn = db.get_connection(db_path) if db_path is not None else db.get_connection()
    db.init_schema(conn)

    brands = config_loader.load_brands()
    prompts = config_loader.load_prompts()
    brand_ids = repo.upsert_brands(conn, brands)
    prompt_ids = repo.upsert_prompts(conn, prompts)

    active_providers = config_loader.get_active_providers()
    skipped = config_loader.skipped_providers()
    for provider_name in skipped:
        logger.warning(
            "skipping %s: %s not set", provider_name, config_loader.PROVIDER_KEY_ENV[provider_name]
        )
    if not active_providers:
        raise config_loader.ConfigError("no provider API keys are set -- add at least one to .env")

    provider_instances = {
        name: PROVIDER_CLASSES[name](
            api_key=os.environ[config_loader.PROVIDER_KEY_ENV[name]], model_name=model_name
        )
        for name, model_name in active_providers.items()
    }

    sentiment_client = None
    if os.environ.get("ANTHROPIC_API_KEY"):
        sentiment_client = sentiment_analysis.build_client(
            api_key=os.environ["ANTHROPIC_API_KEY"],
            model_name=os.environ.get("ANTHROPIC_SENTIMENT_MODEL", "claude-haiku-4-5-20251001"),
        )
    else:
        logger.warning("skipping sentiment analysis: ANTHROPIC_API_KEY not set")

    run_id = repo.create_run(
        conn,
        label=label,
        config_snapshot={
            "active_providers": active_providers,
            "skipped_providers": skipped,
            "brand_names": [b.name for b in brands],
            "prompt_keys": [p.prompt_key for p in prompts],
            "sentiment_enabled": sentiment_client is not None,
        },
    )

    for prompt in prompts:
        prompt_id = prompt_ids[prompt.prompt_key]
        for provider_name, provider in provider_instances.items():
            try:
                result = provider.query(prompt.text)
            except Exception as exc:  # noqa: BLE001 -- one bad provider must not abort the run
                result = ProviderResponse(
                    raw_text=None, citations=[], model_name=provider.model_name, latency_ms=None, error=str(exc)
                )

            response_id = repo.insert_platform_response(
                conn,
                run_id=run_id,
                prompt_id=prompt_id,
                platform=provider_name,
                model_name=result.model_name,
                raw_text=result.raw_text,
                citations=result.citations,
                latency_ms=result.latency_ms,
                error=result.error,
            )

            if result.error is not None or not result.raw_text:
                continue

            for brand in brands:
                match = mentions_analysis.detect_mention(result.raw_text, brand)
                domain_cited = citations_analysis.is_domain_cited(brand, result.citations, result.raw_text)

                sentiment_label = sentiment_score = None
                if match.mentioned and sentiment_client is not None:
                    sentiment_label, sentiment_score = sentiment_analysis.classify_sentiment(
                        sentiment_client, brand.name, result.raw_text
                    )

                repo.insert_mention(
                    conn,
                    response_id=response_id,
                    brand_id=brand_ids[brand.name],
                    mentioned=match.mentioned,
                    position_rank=match.position_rank,
                    sentiment_label=sentiment_label,
                    sentiment_score=sentiment_score,
                    domain_cited=domain_cited,
                    matched_snippet=match.matched_snippet,
                    needs_review=match.needs_review,
                )

    repo.finish_run(conn, run_id)
    conn.close()
    return run_id


def reanalyze(db_path: Path | str | None = None, run_id: int | None = None) -> int:
    """Recompute mentions/citations/sentiment for already-stored raw_text,
    without re-querying provider APIs. Use after an analysis-logic fix so
    existing responses reflect it without spending on new API calls."""
    conn = db.get_connection(db_path) if db_path is not None else db.get_connection()
    db.init_schema(conn)

    brands = config_loader.load_brands()
    brand_ids = repo.upsert_brands(conn, brands)

    sentiment_client = None
    if os.environ.get("ANTHROPIC_API_KEY"):
        sentiment_client = sentiment_analysis.build_client(
            api_key=os.environ["ANTHROPIC_API_KEY"],
            model_name=os.environ.get("ANTHROPIC_SENTIMENT_MODEL", "claude-haiku-4-5-20251001"),
        )
    else:
        logger.warning("skipping sentiment analysis: ANTHROPIC_API_KEY not set")

    responses = repo.raw_responses(conn, run_id=run_id)
    reanalyzed = 0
    for response in responses:
        if response["error"] is not None or not response["raw_text"]:
            continue

        repo.delete_mentions_for_response(conn, response["id"])
        citations = json.loads(response["citations_json"] or "[]")

        for brand in brands:
            match = mentions_analysis.detect_mention(response["raw_text"], brand)
            domain_cited = citations_analysis.is_domain_cited(brand, citations, response["raw_text"])

            sentiment_label = sentiment_score = None
            if match.mentioned and sentiment_client is not None:
                sentiment_label, sentiment_score = sentiment_analysis.classify_sentiment(
                    sentiment_client, brand.name, response["raw_text"]
                )

            repo.insert_mention(
                conn,
                response_id=response["id"],
                brand_id=brand_ids[brand.name],
                mentioned=match.mentioned,
                position_rank=match.position_rank,
                sentiment_label=sentiment_label,
                sentiment_score=sentiment_score,
                domain_cited=domain_cited,
                matched_snippet=match.matched_snippet,
                needs_review=match.needs_review,
            )
        reanalyzed += 1

    conn.close()
    return reanalyzed
