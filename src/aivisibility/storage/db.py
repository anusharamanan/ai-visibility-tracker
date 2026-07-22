"""SQLite schema creation for the AI visibility tracker.

No ORM: this is a single-purpose personal tool, so plain sqlite3 plus a
thin repository layer (see repository.py) is enough.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parents[3] / "data" / "aivisibility.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS brands (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    brand_type TEXT NOT NULL CHECK (brand_type IN ('owned', 'competitor')),
    domain TEXT NOT NULL,
    aliases TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS prompts (
    id INTEGER PRIMARY KEY,
    prompt_key TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    text TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    label TEXT,
    config_snapshot TEXT
);

CREATE TABLE IF NOT EXISTS platform_responses (
    id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES runs(id),
    prompt_id INTEGER NOT NULL REFERENCES prompts(id),
    platform TEXT NOT NULL,
    model_name TEXT NOT NULL,
    raw_text TEXT,
    citations_json TEXT,
    latency_ms INTEGER,
    error TEXT
);

CREATE TABLE IF NOT EXISTS mentions (
    id INTEGER PRIMARY KEY,
    response_id INTEGER NOT NULL REFERENCES platform_responses(id),
    brand_id INTEGER NOT NULL REFERENCES brands(id),
    mentioned INTEGER NOT NULL DEFAULT 0,
    position_rank INTEGER,
    sentiment_label TEXT,
    sentiment_score REAL,
    domain_cited INTEGER NOT NULL DEFAULT 0,
    matched_snippet TEXT,
    needs_review INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_platform_responses_run ON platform_responses(run_id);
CREATE INDEX IF NOT EXISTS idx_mentions_response ON mentions(response_id);
CREATE INDEX IF NOT EXISTS idx_mentions_brand ON mentions(brand_id);
"""


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()
