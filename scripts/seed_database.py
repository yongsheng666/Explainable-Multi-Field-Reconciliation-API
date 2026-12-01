"""Seed the SQLite reference database from data/reference_items.csv.

Use this when the CSV has changed or when rebuilding the database from scratch.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.database import DEFAULT_CSV_PATH, get_db_path, seed_from_csv

# Command-line entry point. This script is intentionally small because the
# detailed seeding logic lives in app/database.py.
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed project SQLite database from a local reference CSV.")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV_PATH, help="Reference CSV path. Default: data/reference_items.csv")
    args = parser.parse_args()
    count = seed_from_csv(args.csv, get_db_path(), reset=True)
    print(f"Seeded {count} reference items from {args.csv} into {get_db_path()}")
