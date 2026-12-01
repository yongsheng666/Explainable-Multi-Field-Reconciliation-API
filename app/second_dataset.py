"""Second query dataset and combined-output helpers.

Outstanding reconciliation projects should be tested with data separate from
the reference dataset. This module treats `data/second_query_dataset.csv` as a
small external query dataset: each row is a messy record that needs to be
reconciled against the HPB reference database. The app can display this process
and export the combined result as CSV.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any

from app.database import BASE_DIR, candidate_items, get_item
from app.matching import reconcile

SECOND_DATASET_PATH = BASE_DIR / "data" / "second_query_dataset.csv"


def load_second_dataset(limit: int | None = None) -> list[dict[str, str]]:
    """Load messy external query records from CSV."""
    with open(SECOND_DATASET_PATH, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return rows[:limit] if limit else rows


def reconcile_second_dataset(top_k: int = 3, limit: int | None = None) -> list[dict[str, Any]]:
    """Reconcile each second-dataset row and attach the best candidate."""
    outputs: list[dict[str, Any]] = []
    for row in load_second_dataset(limit=limit):
        query = {
            "name": row.get("query_name", ""),
            "address": row.get("query_address", ""),
            "category": row.get("query_category", ""),
        }
        candidates = candidate_items(query)
        results = reconcile(query, candidates, top_k=top_k)
        top = results[0] if results else {}
        expected_id = row.get("expected_match_id", "")
        expected_item = get_item(expected_id) if expected_id and expected_id != "NO_MATCH" else None
        outputs.append(
            {
                "query_id": row.get("query_id", ""),
                "query_name": row.get("query_name", ""),
                "query_address": row.get("query_address", ""),
                "query_category": row.get("query_category", ""),
                "expected_match_id": expected_id,
                "expected_name": expected_item.get("name") if expected_item else "",
                "matched_id": top.get("id", "NO_RESULT"),
                "matched_name": top.get("name", "No result"),
                "matched_address": top.get("address", ""),
                "matched_category": top.get("category", ""),
                "overall_score": top.get("overall_score", 0),
                "decision": top.get("decision", "No result"),
                "reason": top.get("explanation", {}).get("reason", "No explanation"),
                "correct_top1": str(top.get("id")) == expected_id if expected_id and expected_id != "NO_MATCH" else top.get("decision") == "No strong match",
                "candidate_count": len(candidates),
            }
        )
    return outputs


def combined_csv_text(rows: list[dict[str, Any]] | None = None) -> str:
    """Return reconciled second-dataset output as CSV text."""
    rows = rows if rows is not None else reconcile_second_dataset()
    fieldnames = [
        "query_id", "query_name", "query_address", "query_category",
        "expected_match_id", "matched_id", "matched_name", "matched_address",
        "matched_category", "overall_score", "decision", "reason", "correct_top1"
    ]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()
