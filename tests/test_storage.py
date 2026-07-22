import pytest

from aivisibility.config_loader import Brand, Prompt
from aivisibility.storage import db, repository as repo


@pytest.fixture
def conn():
    c = db.get_connection(":memory:")
    db.init_schema(c)
    yield c
    c.close()


def _seed_brand_and_prompt(conn):
    brand_ids = repo.upsert_brands(conn, [Brand("Country Road", "owned", "countryroad.com.au", ["Country Road"])])
    prompt_ids = repo.upsert_prompts(conn, [Prompt("best_au_workwear", "general_discovery", "best workwear?")])
    return brand_ids["Country Road"], prompt_ids["best_au_workwear"]


def test_upsert_brands_is_idempotent_and_returns_ids(conn):
    brands = [
        Brand("Country Road", "owned", "countryroad.com.au", ["Country Road"]),
        Brand("Cue", "competitor", "cue.cc", ["Cue"]),
    ]
    ids_1 = repo.upsert_brands(conn, brands)
    ids_2 = repo.upsert_brands(conn, brands)

    assert ids_1 == ids_2
    count = conn.execute("SELECT COUNT(*) AS n FROM brands").fetchone()["n"]
    assert count == 2


def test_upsert_prompts_is_idempotent(conn):
    prompts = [Prompt("a", "general_discovery", "hi")]
    ids_1 = repo.upsert_prompts(conn, prompts)
    ids_2 = repo.upsert_prompts(conn, prompts)
    assert ids_1 == ids_2
    count = conn.execute("SELECT COUNT(*) AS n FROM prompts").fetchone()["n"]
    assert count == 1


def test_run_lifecycle(conn):
    run_id = repo.create_run(conn, label="test run", config_snapshot={"active_providers": ["anthropic"]})
    runs = repo.list_runs(conn)
    assert len(runs) == 1
    assert runs[0]["finished_at"] is None

    repo.finish_run(conn, run_id)
    runs = repo.list_runs(conn)
    assert runs[0]["finished_at"] is not None


def test_platform_response_and_mention_round_trip(conn):
    brand_id, prompt_id = _seed_brand_and_prompt(conn)
    run_id = repo.create_run(conn, label=None, config_snapshot={})

    response_id = repo.insert_platform_response(
        conn,
        run_id=run_id,
        prompt_id=prompt_id,
        platform="anthropic",
        model_name="claude-sonnet-5",
        raw_text="Country Road is a great pick.",
        citations=["https://www.countryroad.com.au/product/1"],
        latency_ms=1200,
        error=None,
    )
    repo.insert_mention(
        conn,
        response_id=response_id,
        brand_id=brand_id,
        mentioned=True,
        position_rank=1,
        domain_cited=True,
        matched_snippet="Country Road",
        needs_review=True,
    )

    responses = repo.get_responses_for_run(conn, run_id)
    assert len(responses) == 1
    assert responses[0]["raw_text"] == "Country Road is a great pick."
    assert responses[0]["error"] is None

    mentions = repo.mentions_for_response(conn, response_id)
    assert len(mentions) == 1
    assert mentions[0]["mentioned"] == 1
    assert mentions[0]["needs_review"] == 1


def test_platform_response_stores_error_without_raw_text(conn):
    _, prompt_id = _seed_brand_and_prompt(conn)
    run_id = repo.create_run(conn, label=None, config_snapshot={})

    response_id = repo.insert_platform_response(
        conn,
        run_id=run_id,
        prompt_id=prompt_id,
        platform="openai",
        model_name="gpt-5-mini",
        raw_text=None,
        citations=None,
        latency_ms=None,
        error="timeout",
    )
    row = repo.get_responses_for_run(conn, run_id)[0]
    assert row["id"] == response_id
    assert row["raw_text"] is None
    assert row["error"] == "timeout"


def test_mention_rate_by_brand_groups_correctly(conn):
    brand_id, prompt_id = _seed_brand_and_prompt(conn)
    run_id = repo.create_run(conn, label=None, config_snapshot={})

    for mentioned in (True, False):
        response_id = repo.insert_platform_response(
            conn,
            run_id=run_id,
            prompt_id=prompt_id,
            platform="anthropic",
            model_name="claude-sonnet-5",
            raw_text="text",
            citations=[],
            latency_ms=100,
            error=None,
        )
        repo.insert_mention(conn, response_id=response_id, brand_id=brand_id, mentioned=mentioned)

    rows = repo.mention_rate_by_brand(conn, run_id=run_id)
    assert len(rows) == 1
    assert rows[0]["total_responses"] == 2
    assert rows[0]["mentioned_count"] == 1
    assert rows[0]["mention_rate"] == 0.5


def test_raw_responses_filters_by_needs_review(conn):
    brand_id, prompt_id = _seed_brand_and_prompt(conn)
    run_id = repo.create_run(conn, label=None, config_snapshot={})

    r1 = repo.insert_platform_response(
        conn, run_id=run_id, prompt_id=prompt_id, platform="anthropic",
        model_name="m", raw_text="t1", citations=[], latency_ms=1, error=None,
    )
    repo.insert_mention(conn, response_id=r1, brand_id=brand_id, mentioned=True, needs_review=True)

    r2 = repo.insert_platform_response(
        conn, run_id=run_id, prompt_id=prompt_id, platform="anthropic",
        model_name="m", raw_text="t2", citations=[], latency_ms=1, error=None,
    )
    repo.insert_mention(conn, response_id=r2, brand_id=brand_id, mentioned=True, needs_review=False)

    flagged = repo.raw_responses(conn, run_id=run_id, needs_review=True)
    assert [r["id"] for r in flagged] == [r1]
