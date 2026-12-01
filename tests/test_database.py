# These tests check the SQLite/database layer rather than the web interface.
from pathlib import Path

from app.database import count_items, get_item, seed_from_csv


def test_seed_database_creates_records(tmp_path):
    """Seeding should load at least 1,000 reference records into SQLite."""
    db_path = tmp_path / "test.db"
    csv_path = Path(__file__).resolve().parents[1] / "data" / "reference_items.csv"
    count = seed_from_csv(csv_path, db_path, reset=True)
    assert count >= 1000


def test_expected_item_exists_in_database(monkeypatch, tmp_path):
    """A known demonstration item should be retrievable from a test database."""
    db_path = tmp_path / "test.db"
    csv_path = Path(__file__).resolve().parents[1] / "data" / "reference_items.csv"
    seed_from_csv(csv_path, db_path, reset=True)
    monkeypatch.setenv("PROJECT_DB", str(db_path))
    assert count_items() >= 1000
    item = get_item("HPB0002")
    assert item is not None
    assert item["name"] == "Wingstop - Hougang Rivercourt"
