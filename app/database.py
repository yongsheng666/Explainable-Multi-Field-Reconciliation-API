"""SQLite data access layer for application."""

# This module intentionally contains all SQLite access code. Keeping database
# logic here prevents routes and matching functions from mixing SQL with UI or
# scoring logic.

from __future__ import annotations

import csv
import os
import sqlite3
from pathlib import Path
from typing import Any, Iterable

# ---------------------------------------------------------------------------
# File locations and SQLite schema
# ---------------------------------------------------------------------------
# BASE_DIR points to the project root. Other paths are built from it so scripts
# work even when they are launched from different working directories.
BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = BASE_DIR / "data" / "project.db"
DEFAULT_CSV_PATH = BASE_DIR / "data" / "reference_items.csv"

# SQL schema for the reference_items table.
# The normalized_* columns store pre-cleaned values to speed up candidate search
# and make search behaviour consistent with the matching functions.
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS reference_items (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    address TEXT NOT NULL,
    category TEXT NOT NULL,
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    latitude REAL,
    longitude REAL,
    normalized_name TEXT NOT NULL,
    normalized_address TEXT NOT NULL,
    normalized_category TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reference_items_name ON reference_items(normalized_name);
CREATE INDEX IF NOT EXISTS idx_reference_items_category ON reference_items(normalized_category);
CREATE INDEX IF NOT EXISTS idx_reference_items_address ON reference_items(normalized_address);
"""


# ---------------------------------------------------------------------------
# Database connection helpers
# ---------------------------------------------------------------------------
def get_db_path() -> Path:
    return Path(os.environ.get("PROJECT_DB", DEFAULT_DB_PATH))


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection and return rows as dictionary-like objects."""
    path = db_path or get_db_path()
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def initialise_database(db_path: Path | None = None) -> None:
    """Create the database table and indexes if they do not already exist."""
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as conn:
        conn.executescript(SCHEMA_SQL)


# ---------------------------------------------------------------------------
# Seeding and self-healing database setup
# ---------------------------------------------------------------------------
def seed_from_csv(csv_path: Path | None = None, db_path: Path | None = None, *, reset: bool = False) -> int:
    """Load reference_items.csv into SQLite.

    Each row is stored with original display values and normalized values. The
    original values are shown to users, while normalized values support search.
    """
    from app.matching import normalize_text, normalize_address, normalize_category

    csv_path = csv_path or DEFAULT_CSV_PATH
    db_path = db_path or get_db_path()
    initialise_database(db_path)

    with connect(db_path) as conn:
        if reset:
            conn.execute("DELETE FROM reference_items")
        with open(csv_path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = []
            for row in reader:
                rows.append(
                    (
                        row["id"],
                        row["name"],
                        row["address"],
                        row["category"],
                        row.get("source", "Synthetic Food Directory"),
                        row.get("external_id", row["id"]),
                        float(row["latitude"]) if row.get("latitude") else None,
                        float(row["longitude"]) if row.get("longitude") else None,
                        normalize_text(row["name"]),
                        normalize_address(row["address"]),
                        normalize_category(row["category"]),
                    )
                )
        conn.executemany(
            """
            INSERT OR REPLACE INTO reference_items
            (id, name, address, category, source, external_id, latitude, longitude,
             normalized_name, normalized_address, normalized_category)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()
    return len(rows)


def ensure_database() -> None:
    """Create and seed the database automatically when it is missing or empty."""
    db_path = get_db_path()
    if not db_path.exists():
        seed_from_csv(reset=True)
        return
    with connect(db_path) as conn:
        exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='reference_items'"
        ).fetchone()
        count = 0
        if exists:
            count = conn.execute("SELECT COUNT(*) AS n FROM reference_items").fetchone()["n"]
    if not exists or count == 0:
        seed_from_csv(reset=True)


# ---------------------------------------------------------------------------
# Data retrieval for pages and API routes
# ---------------------------------------------------------------------------
def list_items(limit: int = 100, offset: int = 0, search: str | None = None) -> list[dict[str, Any]]:
    """Return a page of database records, optionally filtered by search text."""
    ensure_database()
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    with connect() as conn:
        if search:
            q = f"%{search.lower()}%"
            rows = conn.execute(
                """
                SELECT * FROM reference_items
                WHERE lower(name) LIKE ? OR lower(address) LIKE ? OR lower(category) LIKE ?
                ORDER BY name
                LIMIT ? OFFSET ?
                """,
                (q, q, q, limit, offset),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM reference_items ORDER BY name LIMIT ? OFFSET ?", (limit, offset)
            ).fetchall()
    return [dict(row) for row in rows]


def count_items(search: str | None = None) -> int:
    """Count all rows, or all rows matching a search term."""
    ensure_database()
    with connect() as conn:
        if search:
            q = f"%{search.lower()}%"
            row = conn.execute(
                """
                SELECT COUNT(*) AS n FROM reference_items
                WHERE lower(name) LIKE ? OR lower(address) LIKE ? OR lower(category) LIKE ?
                """,
                (q, q, q),
            ).fetchone()
        else:
            row = conn.execute("SELECT COUNT(*) AS n FROM reference_items").fetchone()
    return int(row["n"])


def get_item(item_id: str) -> dict[str, Any] | None:
    """Look up one reference item by ID for /api/items/{item_id}."""
    ensure_database()
    with connect() as conn:
        row = conn.execute("SELECT * FROM reference_items WHERE id = ?", (item_id,)).fetchone()
    return dict(row) if row else None


# Stopwords remove generic terms from candidate search. For example, "food"
# or "street" alone would match too many rows, so the app gives priority to
# more distinctive tokens such as brand names, town names, or block numbers.
SEARCH_STOPWORDS = {
    "the", "and", "pte", "ltd", "limited", "private", "company", "singapore",
    "services", "service", "trading", "enterprise", "enterprises", "holdings",
    "road", "street", "avenue", "drive", "block", "building", "floor", "unit",
    "hawker", "centre", "center", "market", "food", "and",
}


def _tokens_for_candidate_search(query: dict[str, Any], max_tokens: int = 10) -> list[str]:
    """Extract useful tokens from a query for database candidate retrieval."""
    from app.matching import normalize_text, normalize_address, normalize_category

    text = " ".join(
        [
            normalize_text(query.get("name", "")),
            normalize_address(query.get("address", "")),
            normalize_text(query.get("category", "")),
        ]
    )
    tokens: list[str] = []
    for token in text.split():
        if len(token) < 3:
            continue
        if token in SEARCH_STOPWORDS:
            continue
        if token not in tokens:
            tokens.append(token)
        if len(tokens) >= max_tokens:
            break
    return tokens


def candidate_items(query: dict[str, Any], limit: int = 2500) -> list[dict[str, Any]]:
    """Return a manageable candidate pool for fuzzy scoring.

    The embedded Singapore F&B outlet dataset has over 1,000 rows. SQLite token retrieval keeps the implementation scalable and demonstrates how the final system can avoid comparing every row for every query.
    """
    ensure_database()
    limit = max(50, min(int(limit or 2500), 10000))
    tokens = _tokens_for_candidate_search(query)
    with connect() as conn:
        if not tokens:
            rows = conn.execute("SELECT * FROM reference_items ORDER BY id LIMIT ?", (limit,)).fetchall()
            return [dict(row) for row in rows]

        # Build a dynamic SQL WHERE clause. Each useful token can match the
        # normalized name, address, or category. This is a simple candidate
        # retrieval step before the more expensive fuzzy scoring step.
        conditions = []
        params: list[str | int] = []
        for token in tokens:
            like = f"%{token}%"
            conditions.append("(normalized_name LIKE ? OR normalized_address LIKE ? OR normalized_category LIKE ?)")
            params.extend([like, like, like])
        where = " OR ".join(conditions)
        sql = f"""
            SELECT * FROM reference_items
            WHERE {where}
            ORDER BY name
            LIMIT ?
        """
        params.append(limit)
        rows = conn.execute(sql, params).fetchall()

        if len(rows) < min(25, limit):
            # Fallback protects broad/odd queries by adding a small generic pool.
            fallback = conn.execute("SELECT * FROM reference_items ORDER BY id LIMIT ?", (limit - len(rows),)).fetchall()
            by_id = {row["id"]: dict(row) for row in rows}
            for row in fallback:
                by_id.setdefault(row["id"], dict(row))
            return list(by_id.values())[:limit]
    return [dict(row) for row in rows]


def all_items() -> list[dict[str, Any]]:
    """Return the complete reference table for evaluation scripts."""
    ensure_database()
    with connect() as conn:
        rows = conn.execute("SELECT * FROM reference_items ORDER BY id").fetchall()
    return [dict(row) for row in rows]
