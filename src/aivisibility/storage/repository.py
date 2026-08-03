"""Typed insert/query helpers over the SQLite schema in db.py.

All dashboard and CLI code should go through these functions rather than
writing inline SQL elsewhere.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# --- brands / prompts (config -> DB) ---------------------------------------


def upsert_brands(conn: sqlite3.Connection, brands) -> dict[str, int]:
    """brands: iterable of config_loader.Brand. Returns {name: brand_id}."""
    ids: dict[str, int] = {}
    for brand in brands:
        conn.execute(
            """
            INSERT INTO brands (name, brand_type, domain, aliases, active)
            VALUES (?, ?, ?, ?, 1)
            ON CONFLICT(name) DO UPDATE SET
                brand_type = excluded.brand_type,
                domain = excluded.domain,
                aliases = excluded.aliases,
                active = 1
            """,
            (brand.name, brand.brand_type, brand.domain, json.dumps(brand.aliases)),
        )
        row = conn.execute("SELECT id FROM brands WHERE name = ?", (brand.name,)).fetchone()
        ids[brand.name] = row["id"]
    conn.commit()
    return ids


def upsert_prompts(conn: sqlite3.Connection, prompts) -> dict[str, int]:
    """prompts: iterable of config_loader.Prompt. Returns {prompt_key: prompt_id}."""
    ids: dict[str, int] = {}
    for prompt in prompts:
        conn.execute(
            """
            INSERT INTO prompts (prompt_key, category, text, active)
            VALUES (?, ?, ?, 1)
            ON CONFLICT(prompt_key) DO UPDATE SET
                category = excluded.category,
                text = excluded.text,
                active = 1
            """,
            (prompt.prompt_key, prompt.category, prompt.text),
        )
        row = conn.execute("SELECT id FROM prompts WHERE prompt_key = ?", (prompt.prompt_key,)).fetchone()
        ids[prompt.prompt_key] = row["id"]
    conn.commit()
    return ids


def get_active_brands(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM brands WHERE active = 1 ORDER BY brand_type, name").fetchall()


def get_active_prompts(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM prompts WHERE active = 1 ORDER BY category, prompt_key").fetchall()


# --- runs --------------------------------------------------------------


def create_run(conn: sqlite3.Connection, label: str | None, config_snapshot: dict) -> int:
    cur = conn.execute(
        "INSERT INTO runs (started_at, label, config_snapshot) VALUES (?, ?, ?)",
        (_now(), label, json.dumps(config_snapshot)),
    )
    conn.commit()
    return cur.lastrowid


def finish_run(conn: sqlite3.Connection, run_id: int) -> None:
    conn.execute("UPDATE runs SET finished_at = ? WHERE id = ?", (_now(), run_id))
    conn.commit()


def list_runs(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM runs ORDER BY started_at DESC").fetchall()


# --- platform_responses / mentions --------------------------------------


def insert_platform_response(
    conn: sqlite3.Connection,
    *,
    run_id: int,
    prompt_id: int,
    platform: str,
    model_name: str,
    raw_text: str | None,
    citations: list[str] | None,
    latency_ms: int | None,
    error: str | None,
) -> int:
    cur = conn.execute(
        """
        INSERT INTO platform_responses
            (run_id, prompt_id, platform, model_name, raw_text, citations_json, latency_ms, error)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id,
            prompt_id,
            platform,
            model_name,
            raw_text,
            json.dumps(citations or []),
            latency_ms,
            error,
        ),
    )
    conn.commit()
    return cur.lastrowid


def insert_mention(
    conn: sqlite3.Connection,
    *,
    response_id: int,
    brand_id: int,
    mentioned: bool,
    position_rank: int | None = None,
    sentiment_label: str | None = None,
    sentiment_score: float | None = None,
    domain_cited: bool = False,
    matched_snippet: str | None = None,
    needs_review: bool = False,
) -> int:
    cur = conn.execute(
        """
        INSERT INTO mentions
            (response_id, brand_id, mentioned, position_rank, sentiment_label,
             sentiment_score, domain_cited, matched_snippet, needs_review)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            response_id,
            brand_id,
            int(mentioned),
            position_rank,
            sentiment_label,
            sentiment_score,
            int(domain_cited),
            matched_snippet,
            int(needs_review),
        ),
    )
    conn.commit()
    return cur.lastrowid


def delete_mentions_for_response(conn: sqlite3.Connection, response_id: int) -> None:
    conn.execute("DELETE FROM mentions WHERE response_id = ?", (response_id,))
    conn.commit()


def get_responses_for_run(conn: sqlite3.Connection, run_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT pr.*, p.prompt_key, p.category, p.text AS prompt_text
        FROM platform_responses pr
        JOIN prompts p ON p.id = pr.prompt_id
        WHERE pr.run_id = ?
        ORDER BY pr.id
        """,
        (run_id,),
    ).fetchall()


def update_mention_sentiment(
    conn: sqlite3.Connection, mention_id: int, sentiment_label: str, sentiment_score: float
) -> None:
    conn.execute(
        "UPDATE mentions SET sentiment_label = ?, sentiment_score = ? WHERE id = ?",
        (sentiment_label, sentiment_score, mention_id),
    )
    conn.commit()


# --- dashboard queries ---------------------------------------------------


def mention_rate_by_brand(conn: sqlite3.Connection, run_id: int | None = None) -> list[sqlite3.Row]:
    where = "WHERE pr.run_id = ?" if run_id is not None else ""
    params = (run_id,) if run_id is not None else ()
    return conn.execute(
        f"""
        SELECT
            b.id AS brand_id,
            b.name AS brand_name,
            b.brand_type AS brand_type,
            COUNT(*) AS total_responses,
            SUM(m.mentioned) AS mentioned_count,
            ROUND(1.0 * SUM(m.mentioned) / COUNT(*), 4) AS mention_rate
        FROM mentions m
        JOIN brands b ON b.id = m.brand_id
        JOIN platform_responses pr ON pr.id = m.response_id
        {where}
        GROUP BY b.id
        ORDER BY mention_rate DESC
        """,
        params,
    ).fetchall()


def mentions_by_platform(conn: sqlite3.Connection, run_id: int | None = None) -> list[sqlite3.Row]:
    where = "WHERE pr.run_id = ?" if run_id is not None else ""
    params = (run_id,) if run_id is not None else ()
    return conn.execute(
        f"""
        SELECT
            pr.platform AS platform,
            b.name AS brand_name,
            b.brand_type AS brand_type,
            COUNT(*) AS total_responses,
            SUM(m.mentioned) AS mentioned_count,
            ROUND(1.0 * SUM(m.mentioned) / COUNT(*), 4) AS mention_rate
        FROM mentions m
        JOIN brands b ON b.id = m.brand_id
        JOIN platform_responses pr ON pr.id = m.response_id
        {where}
        GROUP BY pr.platform, b.id
        ORDER BY pr.platform, mention_rate DESC
        """,
        params,
    ).fetchall()


def mentions_by_category(conn: sqlite3.Connection, run_id: int | None = None) -> list[sqlite3.Row]:
    where = "WHERE pr.run_id = ?" if run_id is not None else ""
    params = (run_id,) if run_id is not None else ()
    return conn.execute(
        f"""
        SELECT
            p.category AS category,
            b.name AS brand_name,
            b.brand_type AS brand_type,
            COUNT(*) AS total_responses,
            SUM(m.mentioned) AS mentioned_count,
            ROUND(1.0 * SUM(m.mentioned) / COUNT(*), 4) AS mention_rate
        FROM mentions m
        JOIN brands b ON b.id = m.brand_id
        JOIN platform_responses pr ON pr.id = m.response_id
        JOIN prompts p ON p.id = pr.prompt_id
        {where}
        GROUP BY p.category, b.id
        ORDER BY p.category, mention_rate DESC
        """,
        params,
    ).fetchall()


def trend_by_brand(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Mention rate per brand per run, ordered by run start time -- the
    dashboard should show an empty-state itself when fewer than 2 runs
    exist."""
    return conn.execute(
        """
        SELECT
            r.id AS run_id,
            r.started_at AS started_at,
            r.label AS label,
            b.name AS brand_name,
            b.brand_type AS brand_type,
            COUNT(*) AS total_responses,
            SUM(m.mentioned) AS mentioned_count,
            ROUND(1.0 * SUM(m.mentioned) / COUNT(*), 4) AS mention_rate
        FROM mentions m
        JOIN brands b ON b.id = m.brand_id
        JOIN platform_responses pr ON pr.id = m.response_id
        JOIN runs r ON r.id = pr.run_id
        GROUP BY r.id, b.id
        ORDER BY r.started_at, b.name
        """
    ).fetchall()


def sentiment_summary(conn: sqlite3.Connection, run_id: int | None = None) -> list[sqlite3.Row]:
    where = "WHERE m.mentioned = 1"
    params: tuple = ()
    if run_id is not None:
        where += " AND pr.run_id = ?"
        params = (run_id,)
    return conn.execute(
        f"""
        SELECT
            b.name AS brand_name,
            m.sentiment_label AS sentiment_label,
            COUNT(*) AS count
        FROM mentions m
        JOIN brands b ON b.id = m.brand_id
        JOIN platform_responses pr ON pr.id = m.response_id
        {where}
        GROUP BY b.id, m.sentiment_label
        ORDER BY b.name, m.sentiment_label
        """,
        params,
    ).fetchall()


def citation_summary(conn: sqlite3.Connection, run_id: int | None = None) -> list[sqlite3.Row]:
    where = "WHERE m.mentioned = 1"
    params: tuple = ()
    if run_id is not None:
        where += " AND pr.run_id = ?"
        params = (run_id,)
    return conn.execute(
        f"""
        SELECT
            pr.platform AS platform,
            b.name AS brand_name,
            COUNT(*) AS mention_count,
            SUM(m.domain_cited) AS cited_count
        FROM mentions m
        JOIN brands b ON b.id = m.brand_id
        JOIN platform_responses pr ON pr.id = m.response_id
        {where}
        GROUP BY pr.platform, b.id
        ORDER BY pr.platform, b.name
        """,
        params,
    ).fetchall()


def raw_responses(
    conn: sqlite3.Connection,
    run_id: int | None = None,
    platform: str | None = None,
    needs_review: bool | None = None,
) -> list[sqlite3.Row]:
    clauses = []
    params: list = []
    if run_id is not None:
        clauses.append("pr.run_id = ?")
        params.append(run_id)
    if platform is not None:
        clauses.append("pr.platform = ?")
        params.append(platform)
    if needs_review is not None:
        clauses.append("EXISTS (SELECT 1 FROM mentions m WHERE m.response_id = pr.id AND m.needs_review = ?)")
        params.append(int(needs_review))
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return conn.execute(
        f"""
        SELECT pr.*, p.prompt_key, p.category, p.text AS prompt_text
        FROM platform_responses pr
        JOIN prompts p ON p.id = pr.prompt_id
        {where}
        ORDER BY pr.run_id DESC, pr.id
        """,
        params,
    ).fetchall()


def mentions_for_response(conn: sqlite3.Connection, response_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT m.*, b.name AS brand_name, b.brand_type AS brand_type
        FROM mentions m
        JOIN brands b ON b.id = m.brand_id
        WHERE m.response_id = ?
        ORDER BY b.brand_type, b.name
        """,
        (response_id,),
    ).fetchall()
