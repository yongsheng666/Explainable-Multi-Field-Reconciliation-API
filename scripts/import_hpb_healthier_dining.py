"""Import the included Singapore HPB Healthier Dining Partners sample into the application.

The official source selected for the project is:
Health Promotion Board, Healthier Dining Partners - F&B Partners, data.gov.sg.

This script defaults to the bundled offline CSV so the application can be run
without Internet access during marking. It can also fetch from data.gov.sg on a
machine with Internet access using --remote.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any, Iterable, Mapping
from urllib.parse import urlencode
from urllib.request import urlopen

# ---------------------------------------------------------------------------
# Project paths and dataset metadata
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.database import BASE_DIR, seed_from_csv  # noqa: E402

DATASET_ID = "d_c475b9170c08f90580f4041bffd51639"
SOURCE_PATH = BASE_DIR / "data" / "sg_healthier_dining_partners_sample.csv"
REFERENCE_PATH = BASE_DIR / "data" / "reference_items.csv"
SOURCE_NAME = "HPB Healthier Dining Partners - F&B Partners"


# ---------------------------------------------------------------------------
# Field mapping from HPB-style source rows to project reference rows
# ---------------------------------------------------------------------------
def source_row_to_reference_item(row: Mapping[str, str], index: int) -> dict[str, str]:
    """Map the HPB F&B partner fields into the project reference schema."""
    name = (row.get("Name_of_Outlet") or row.get("Name Of Outlet") or row.get("name") or "").strip()
    address = (row.get("Outlet_Address") or row.get("Outlet Address") or row.get("address") or "").strip()
    category_parts = [
        (row.get("Category") or "").strip(),
        (row.get("FnB_Setting") or row.get("FnB Setting") or "").strip(),
        (row.get("Dining_Concept") or row.get("Dining Concept") or "").strip(),
    ]
    category = " | ".join(part for part in category_parts if part) or "F&B Outlet"
    external = str(row.get("_id") or row.get("id") or index)
    return {
        "id": f"HPB{index:04d}",
        "name": name,
        "address": address,
        "category": category,
        "source": SOURCE_NAME,
        "external_id": f"HPB-FNB-{external}",
        "latitude": "",
        "longitude": "",
    }


def read_local_rows(path: Path = SOURCE_PATH) -> list[dict[str, str]]:
    """Read the bundled offline CSV included in the ZIP file."""
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fetch_remote_rows(limit: int = 2500) -> list[dict[str, Any]]:
    """Fetch rows from data.gov.sg datastore_search API.

    This is optional and is not required for normal offline use because the ZIP
    includes a packaged working dataset.
    """
    rows: list[dict[str, Any]] = []
    offset = 0
    page_size = min(1000, max(1, limit))
    while len(rows) < limit:
        params = urlencode({"resource_id": DATASET_ID, "limit": page_size, "offset": offset})
        url = f"https://data.gov.sg/api/action/datastore_search?{params}"
        with urlopen(url, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
        batch = payload.get("result", {}).get("records", [])
        if not batch:
            break
        rows.extend(batch)
        offset += len(batch)
        if len(batch) < page_size:
            break
    return rows[:limit]


def convert_rows_to_reference(rows: Iterable[Mapping[str, str]], reference_path: Path = REFERENCE_PATH) -> int:
    """Write mapped rows to data/reference_items.csv for database seeding."""
    reference_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["id", "name", "address", "category", "source", "external_id", "latitude", "longitude"]
    count = 0
    with reference_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for index, row in enumerate(rows, start=1):
            item = source_row_to_reference_item(row, index)
            if not item["name"] or not item["address"]:
                continue
            writer.writerow(item)
            count += 1
    return count


# ---------------------------------------------------------------------------
# Command-line entry point
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Load Singapore HPB Healthier Dining Partners records into SQLite.")
    parser.add_argument("--remote", action="store_true", help="Fetch live rows from data.gov.sg instead of using the bundled CSV.")
    parser.add_argument("--limit", type=int, default=1500, help="Maximum number of rows to load. Default: 1500.")
    parser.add_argument("--no-reset", action="store_true", help="Do not reset the SQLite database before loading.")
    args = parser.parse_args()

    if args.remote:
        rows = fetch_remote_rows(limit=args.limit)
        source_label = "remote data.gov.sg API"
    else:
        rows = read_local_rows(SOURCE_PATH)[: args.limit]
        source_label = "bundled offline CSV"

    converted = convert_rows_to_reference(rows, REFERENCE_PATH)
    seeded = seed_from_csv(REFERENCE_PATH, reset=not args.no_reset)
    print(f"Loaded {converted} HPB F&B partner records from {source_label} and seeded {seeded} rows into SQLite.")


if __name__ == "__main__":
    main()
