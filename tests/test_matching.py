# These tests check the core matching engine: normalisation, ranking,
# explanations and threshold labels.
from app.matching import (
    address_similarity,
    match_decision,
    name_only_match,
    reconcile,
    similarity,
)

CANDIDATES = [
    {"id": "S001", "name": "A.B.C Chicken Rice Stall", "address": "Maxwell Food Centre", "category": "Food Stall"},
    {"id": "S002", "name": "ABC Chicken Rice Express", "address": "Chinatown Complex Market", "category": "Food Stall"},
    {"id": "S003", "name": "ABC Rice House", "address": "Tiong Bahru Market", "category": "Restaurant"},
]


def test_similarity_handles_punctuation_and_extra_words():
    """Names with punctuation or extra words should still be similar."""
    assert similarity("ABC Chicken Rice", "A.B.C Chicken Rice Stall") > 0.8


def test_address_abbreviation_is_normalised():
    """Singapore abbreviation FC should be expanded to Food Centre."""
    assert address_similarity("Maxwell FC", "Maxwell Food Centre") == 1.0


def test_multifield_reconciliation_ranks_expected_candidate_first():
    """Name + address + category evidence should rank the expected item first."""
    query = {"name": "ABC Chicken Rice", "address": "Maxwell FC", "category": "Food Stall"}
    results = reconcile(query, CANDIDATES, top_k=3)
    assert results[0]["id"] == "S001"
    assert results[0]["overall_score"] > 0.9
    assert results[0]["decision"] == "Strong match"
    assert results[0]["is_confident_match"] is True


def test_name_only_can_rank_differently_from_multifield():
    """Name-only fuzzy matching can differ from multi-field ranking."""
    query = {"name": "ABC Chicken Rice", "address": "Maxwell FC", "category": "Food Stall"}
    results = name_only_match(query, CANDIDATES, top_k=3)
    assert results[0]["id"] == "S002"
    assert results[0]["overall_score"] >= 0.9


def test_explanation_contains_required_fields():
    """Each multi-field result should expose the explanation fields used in the UI."""
    query = {"name": "ABC Chicken Rice", "address": "Maxwell FC", "category": "Food Stall"}
    result = reconcile(query, CANDIDATES, top_k=1)[0]
    explanation = result["explanation"]
    assert "name_similarity" in explanation
    assert "address_similarity" in explanation
    assert "category_match" in explanation
    assert "weights" in explanation
    assert "thresholds" in explanation
    assert "evidence_coverage" in explanation
    assert "reason" in explanation
    assert "decision_reason" in explanation


def test_threshold_labels_are_clear():
    """Scores should map to clear user-facing threshold decisions."""
    assert match_decision(0.9) == "Strong match"
    assert match_decision(0.6) == "Possible match"
    assert match_decision(0.2) == "No strong match"
