"""Stress test candidate retrieval and multi-field scoring on larger SQLite tables.

The production ZIP contains a 1,500-record reference database. This script
creates temporary enlarged databases by duplicating those records with unique
IDs, then measures how long candidate retrieval and reconciliation take. The
purpose is not to claim real-world national-scale performance. It gives concrete
evidence that the candidate-retrieval layer has been tested beyond the packaged
sample size.

Run from the project root:
    python scripts/stress_test_candidate_retrieval.py

Outputs:
    reports/stress_test_results.csv
    reports/stress_test_results.json
"""
from __future__ import annotations

import csv
import json
import os
import statistics
import tempfile
import time
from pathlib import Path
from typing import Any
import sys
sys.path.append(str(Path(__file__).resolve().parents[1]))

from app.database import BASE_DIR, DEFAULT_CSV_PATH, candidate_items, seed_from_csv
from app.matching import reconcile

SECOND_DATASET_PATH = BASE_DIR / "data" / "second_query_dataset.csv"
CSV_OUT = BASE_DIR / "reports" / "stress_test_results.csv"
JSON_OUT = BASE_DIR / "reports" / "stress_test_results.json"


def _load_reference_rows() -> list[dict[str, str]]:
    with open(DEFAULT_CSV_PATH, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _load_queries(limit: int = 30) -> list[dict[str, str]]:
    with open(SECOND_DATASET_PATH, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))[:limit]
    return [
        {
            "name": row.get("query_name", ""),
            "address": row.get("query_address", ""),
            "category": row.get("query_category", ""),
        }
        for row in rows
    ]


def _write_scaled_reference_csv(path: Path, target_rows: int) -> int:
    """Write a duplicated reference CSV with unique IDs up to target_rows."""
    base_rows = _load_reference_rows()
    fieldnames = list(base_rows[0].keys())
    written = 0
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        repeat = 0
        while written < target_rows:
            for row in base_rows:
                if written >= target_rows:
                    break
                new_row = dict(row)
                new_row["id"] = f"STRESS{repeat:03d}_{row['id']}"
                new_row["external_id"] = f"STRESS{repeat:03d}_{row.get('external_id', row['id'])}"
                writer.writerow(new_row)
                written += 1
            repeat += 1
    return written


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = int(round((len(ordered) - 1) * pct))
    return ordered[index]


def run_stress_test(target_sizes: list[int] | None = None, query_limit: int = 30) -> list[dict[str, Any]]:
    target_sizes = target_sizes or [1500, 6000, 12000]
    queries = _load_queries(query_limit)
    original_db = os.environ.get("ENTITYBRIDGE_DB")
    results: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        for size in target_sizes:
            csv_path = tmpdir / f"reference_{size}.csv"
            db_path = tmpdir / f"entitybridge_{size}.db"
            actual_rows = _write_scaled_reference_csv(csv_path, size)
            os.environ["ENTITYBRIDGE_DB"] = str(db_path)
            seed_from_csv(csv_path=csv_path, db_path=db_path, reset=True)

            retrieval_latencies: list[float] = []
            reconcile_latencies: list[float] = []
            pool_sizes: list[int] = []

            for query in queries:
                start = time.perf_counter()
                pool = candidate_items(query, limit=2500)
                retrieval_ms = (time.perf_counter() - start) * 1000

                start = time.perf_counter()
                reconcile(query, pool, top_k=3)
                reconcile_ms = (time.perf_counter() - start) * 1000

                retrieval_latencies.append(retrieval_ms)
                reconcile_latencies.append(reconcile_ms)
                pool_sizes.append(len(pool))

            results.append(
                {
                    "reference_rows": actual_rows,
                    "queries_tested": len(queries),
                    "candidate_limit": 2500,
                    "avg_candidate_pool": round(statistics.mean(pool_sizes), 1),
                    "avg_retrieval_ms": round(statistics.mean(retrieval_latencies), 3),
                    "p95_retrieval_ms": round(_percentile(retrieval_latencies, 0.95), 3),
                    "avg_scoring_ms": round(statistics.mean(reconcile_latencies), 3),
                    "p95_scoring_ms": round(_percentile(reconcile_latencies, 0.95), 3),
                    "avg_total_ms": round(statistics.mean([a + b for a, b in zip(retrieval_latencies, reconcile_latencies)]), 3),
                }
            )

    if original_db is None:
        os.environ.pop("ENTITYBRIDGE_DB", None)
    else:
        os.environ["ENTITYBRIDGE_DB"] = original_db

    return results


def write_reports(rows: list[dict[str, Any]]) -> None:
    CSV_OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(CSV_OUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    with open(JSON_OUT, "w", encoding="utf-8") as f:
        json.dump({"stress_test_results": rows}, f, indent=2)


def main() -> None:
    rows = run_stress_test()
    write_reports(rows)
    print(json.dumps(rows, indent=2))
    print(f"Wrote {CSV_OUT}")
    print(f"Wrote {JSON_OUT}")


if __name__ == "__main__":
    main()
