"""Generate labelled evaluation cases from the currently seeded in the project database.

This creates a reproducible labelled test set by sampling existing database items
and producing noisy versions of their names and addresses. The expected match ID
is the original record ID, so the resulting file can be used to evaluate top-k
ranking, precision, recall, F1 and MRR on the active database.
"""
from __future__ import annotations

import argparse
import csv
import random
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.database import all_items
from app.evaluation import LABELLED_CASES_PATH, DIFFICULT_CASES_PATH, NO_MATCH


# ---------------------------------------------------------------------------
# Noise-generation helpers
# ---------------------------------------------------------------------------
def shorten_name(name: str) -> str:
    """Remove common business words and shorten long outlet names for testing."""
    text = re.sub(r"[^A-Za-z0-9\s]", " ", name)
    words = [w for w in text.split() if w.lower() not in {"restaurant", "inc", "corp", "llc", "cafe", "kitchen", "pte", "ltd", "limited", "private", "company", "llp", "singapore"}]
    return " ".join(words[:4]) or name


def noisy_address(address: str) -> str:
    """Convert addresses into realistic partial/abbreviated user inputs."""
    text = address.replace(" STREET", " St").replace(" AVENUE", " Ave").replace(" ROAD", " Rd")
    text = text.replace(" street", " St").replace(" avenue", " Ave").replace(" road", " Rd")
    text = text.replace(" BUILDING", " Bldg").replace(" TOWER", " Twr")
    # Drop ZIP/postal suffix after comma for a realistic partial address query.
    if "," in text:
        text = text.split(",", 1)[0]
    return text.strip()


# ---------------------------------------------------------------------------
# Labelled case creation
# ---------------------------------------------------------------------------
def make_case(case_id: str, item: dict[str, Any], case_type: str) -> dict[str, str]:
    """Create one positive labelled case from an existing database item."""
    if case_type == "name_only":
        return {
            "case_id": case_id,
            "input_name": shorten_name(item["name"]),
            "input_address": "",
            "input_category": "",
            "expected_match_id": item["id"],
            "case_type": case_type,
            "notes": "Name-only derived case from active reference database.",
        }
    if case_type == "partial_address":
        return {
            "case_id": case_id,
            "input_name": shorten_name(item["name"]),
            "input_address": noisy_address(item["address"]),
            "input_category": item.get("category", ""),
            "expected_match_id": item["id"],
            "case_type": case_type,
            "notes": "Name, partial address and category derived from active reference database.",
        }
    return {
        "case_id": case_id,
        "input_name": item["name"],
        "input_address": item["address"],
        "input_category": item.get("category", ""),
        "expected_match_id": item["id"],
        "case_type": case_type,
        "notes": "Near-exact case derived from active reference database.",
    }


def make_negative(case_id: str, index: int) -> dict[str, str]:
    """Create a no-match case to test threshold handling."""
    return {
        "case_id": case_id,
        "input_name": f"Nonexistent Test Venue {index}",
        "input_address": f"999 Unknown Road {index}",
        "input_category": "Imaginary Cuisine",
        "expected_match_id": NO_MATCH,
        "case_type": "negative_no_match",
        "notes": "Synthetic negative case used to evaluate threshold handling.",
    }


def write_cases(cases: list[dict[str, str]], path: Path) -> None:
    """Write generated labelled cases to CSV with consistent column order."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["case_id", "input_name", "input_address", "input_category", "expected_match_id", "case_type", "notes"]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(cases)


# ---------------------------------------------------------------------------
# Command-line entry point
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Generate labelled evaluation cases from the active database.")
    parser.add_argument("--count", type=int, default=120, help="Total number of labelled cases. Default: 120.")
    parser.add_argument("--negative", type=int, default=20, help="Number of no-match cases. Default: 20.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed. Default: 42.")
    parser.add_argument("--output", type=Path, default=LABELLED_CASES_PATH, help="Output labelled cases CSV.")
    parser.add_argument("--difficult-output", type=Path, default=DIFFICULT_CASES_PATH, help="Output difficult cases CSV.")
    args = parser.parse_args()

    items = all_items()
    if not items:
        raise SystemExit("No database items found. Seed or import the database first.")

    random.seed(args.seed)
    positives_needed = max(1, args.count - args.negative)
    sample = random.sample(items, min(positives_needed, len(items)))
    types = ["near_exact", "partial_address", "name_only"]
    cases: list[dict[str, str]] = []
    for i, item in enumerate(sample, start=1):
        cases.append(make_case(f"Q{i:03d}", item, types[(i - 1) % len(types)]))

    for j in range(1, args.negative + 1):
        cases.append(make_negative(f"N{j:03d}", j))

    write_cases(cases, args.output)

    # Keep a smaller subset for qualitative inspection.
    difficult = []
    for case in cases[:8]:
        difficult.append(
            {
                "case_id": case["case_id"],
                "input_name": case["input_name"],
                "input_address": case["input_address"],
                "input_category": case["input_category"],
                "expected_match_id": case["expected_match_id"],
                "difficulty": case["case_type"],
                "inspection_focus": "Inspect whether the explanation and threshold decision are appropriate for this noisy query.",
            }
        )
    for case in cases[-4:]:
        difficult.append(
            {
                "case_id": case["case_id"],
                "input_name": case["input_name"],
                "input_address": case["input_address"],
                "input_category": case["input_category"],
                "expected_match_id": case["expected_match_id"],
                "difficulty": case["case_type"],
                "inspection_focus": "Check that the system avoids overconfident matches for a no-match query.",
            }
        )
    with args.difficult_output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["case_id", "input_name", "input_address", "input_category", "expected_match_id", "difficulty", "inspection_focus"],
        )
        writer.writeheader()
        writer.writerows(difficult)

    print(f"Wrote {len(cases)} labelled cases to {args.output}")
    print(f"Wrote {len(difficult)} difficult cases to {args.difficult_output}")


if __name__ == "__main__":
    main()
