"""Tests for final outstanding-project features: OpenRefine-style API and second dataset export."""
from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.main import app
from app.openrefine import reconcile_openrefine_batch, service_metadata
from app.second_dataset import combined_csv_text, load_second_dataset, reconcile_second_dataset

client = TestClient(app)


def test_openrefine_metadata_contains_required_fields():
    metadata = service_metadata()
    assert metadata["name"].startswith("Singapore")
    assert metadata["identifierSpace"]
    assert metadata["schemaSpace"]
    assert metadata["defaultTypes"]


def test_openrefine_batch_returns_reconciliation_result():
    queries = {
        "q0": {
            "query": "Wingstop Hougang Rivercourt",
            "properties": [
                {"id": "address", "v": "377 Hougang St 32"},
                {"id": "category", "v": "Fast Food"},
            ],
        }
    }
    result = reconcile_openrefine_batch(queries)
    assert "q0" in result
    assert result["q0"]["result"]
    assert result["q0"]["result"][0]["id"] == "HPB0002"
    assert "score" in result["q0"]["result"][0]


def test_openrefine_http_endpoint_accepts_form_queries():
    queries = json.dumps({
        "q0": {"query": "Wingstop Hougang Rivercourt", "address": "377 Hougang St 32", "category": "Fast Food"}
    })
    response = client.post("/openrefine", data={"queries": queries})
    assert response.status_code == 200
    payload = response.json()
    assert payload["q0"]["result"][0]["id"] == "HPB0002"


def test_second_dataset_loads_and_reconciles():
    rows = load_second_dataset(limit=3)
    assert rows
    output = reconcile_second_dataset(limit=3)
    assert len(output) == 3
    assert {"query_id", "matched_id", "overall_score", "decision", "reason"}.issubset(output[0])


def test_combined_csv_export_contains_expected_columns():
    csv_text = combined_csv_text(reconcile_second_dataset(limit=3))
    assert "query_id,query_name" in csv_text
    assert "matched_id" in csv_text
    assert "decision" in csv_text


def test_export_route_returns_csv():
    response = client.get("/export/reconciled.csv")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "matched_id" in response.text
