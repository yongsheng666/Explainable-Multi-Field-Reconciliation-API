"""Tests for the added evidence-strengthening features."""
from app.matching import reconcile
from scripts.stress_test_candidate_retrieval import run_stress_test


def test_missing_address_and_category_can_still_return_strong_name_match():
    """Adaptive weighting prevents blank fields from capping a name-only query."""
    candidates = [
        {"id": "A", "name": "Wingstop Hougang Rivercourt", "address": "377 Hougang Street 32", "category": "Fast Food"},
        {"id": "B", "name": "Different Outlet", "address": "1 Example Road", "category": "Restaurant"},
    ]
    results = reconcile({"name": "Wingstop Hougang Rivercourt", "address": "", "category": ""}, candidates, top_k=1)
    assert results[0]["id"] == "A"
    assert results[0]["overall_score"] >= 0.8
    assert results[0]["explanation"]["evidence_coverage"] == 0.45
    assert results[0]["explanation"]["effective_weights"]["name"] == 1.0


def test_candidate_retrieval_stress_test_runs_on_scaled_database():
    """A small scaled run checks the stress-test script without making tests slow."""
    rows = run_stress_test(target_sizes=[1500], query_limit=3)
    assert rows[0]["reference_rows"] == 1500
    assert rows[0]["queries_tested"] == 3
    assert rows[0]["avg_total_ms"] > 0
