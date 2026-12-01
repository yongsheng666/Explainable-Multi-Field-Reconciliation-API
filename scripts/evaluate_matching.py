"""Run application labelled evaluation from the command line.

Usage:
    python scripts/evaluate_matching.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.database import ensure_database  # noqa: E402
from app.evaluation import evaluate_all, inspect_difficult_cases  # noqa: E402


# This command-line script mirrors the /evaluation page. It is useful when the
# report needs CSV/JSON output files for tables or screenshots.
def main() -> None:
    ensure_database()
    evaluation = evaluate_all(top_k=3)
    difficult = inspect_difficult_cases(top_k=3)

    print("Application labelled evaluation")
    print("=" * 38)
    print(f"Reference items: {evaluation['reference_item_count']}")
    print(f"Labelled cases:  {evaluation['case_count']}")
    print()

    # Print the same core metrics shown in the web dashboard.
    print("Method summary")
    print("-" * 38)
    for row in evaluation["summaries"]:
        print(
            f"{row['method']:<16} "
            f"Precision={row['precision']:.3f}  "
            f"Recall={row['recall']:.3f}  "
            f"F1={row['f1']:.3f}  "
            f"Top-1={row['top1_accuracy']:.3f}  "
            f"Top-3={row['topk_accuracy']:.3f}  "
            f"MRR={row['mrr']:.3f}  "
            f"Latency={row['average_latency_ms']:.3f}ms"
        )

    print()
    print("Difficult-case inspection")
    print("-" * 38)
    for row in difficult:
        print(
            f"{row['case_id']}: {row['difficulty']} | "
            f"Expected={row['expected_match_id']} | "
            f"Top={row['top_candidate_id']} | "
            f"Score={row['top_score']} | "
            f"Decision={row['decision']}"
        )
        print(f"  Reason: {row['reason']}")

    # Save machine-readable outputs so the report can cite exact evaluation
    # numbers rather than screenshots only.
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    output_path = reports / "evaluation_results.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump({"evaluation": evaluation, "difficult_cases": difficult}, f, indent=2)

    summary_path = reports / "evaluation_summary.csv"
    with open(summary_path, "w", newline="", encoding="utf-8") as f:
        fieldnames = [
            "method", "cases", "precision", "recall", "f1", "top1_accuracy",
            "topk_accuracy", "mrr", "average_latency_ms", "tp", "fp", "fn", "tn"
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in evaluation["summaries"]:
            writer.writerow({key: row[key] for key in fieldnames})

    difficult_path = reports / "difficult_case_results.csv"
    with open(difficult_path, "w", newline="", encoding="utf-8") as f:
        fieldnames = [
            "case_id", "difficulty", "expected_match_id", "top_candidate_id",
            "top_candidate_name", "top_score", "decision", "candidate_pool_size",
            "reason", "inspection_focus"
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in difficult:
            writer.writerow({key: row.get(key, "") for key in fieldnames})

    print()
    print(f"Saved JSON results to {output_path}")
    print(f"Saved summary CSV to {summary_path}")
    print(f"Saved difficult-case CSV to {difficult_path}")


if __name__ == "__main__":
    main()
