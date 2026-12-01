# These tests check that labelled evaluation is available and returns the
# metrics required by the report.
from app.evaluation import evaluate_all, inspect_difficult_cases, load_labelled_cases


def test_labelled_cases_are_available():
    """The packaged app should include enough labelled cases for evaluation."""
    cases = load_labelled_cases()
    assert len(cases) >= 15
    assert {"case_id", "input_name", "expected_match_id"}.issubset(cases[0].keys())


def test_evaluation_returns_required_metrics():
    """Evaluation should compare all three methods and expose required metrics."""
    evaluation = evaluate_all(top_k=3)
    assert evaluation["case_count"] >= 15
    methods = {summary["method"]: summary for summary in evaluation["summaries"]}
    assert {"Exact match", "Name-only fuzzy", "Multi-field"}.issubset(methods.keys())
    for summary in methods.values():
        for metric in ["precision", "recall", "f1", "top1_accuracy", "topk_accuracy", "mrr", "average_latency_ms"]:
            assert metric in summary


def test_multifield_has_evaluation_details():
    """Multi-field evaluation should include per-case details for inspection."""
    evaluation = evaluate_all(top_k=3)
    multifield = next(summary for summary in evaluation["summaries"] if summary["method"] == "Multi-field")
    assert len(multifield["details"]) == evaluation["case_count"]
    assert multifield["topk_accuracy"] >= 0.8


def test_difficult_cases_include_explanation_reasons():
    """Difficult-case inspection should include explanation reasons."""
    cases = inspect_difficult_cases(top_k=3)
    assert len(cases) >= 5
    assert all("reason" in case and case["reason"] for case in cases)
    assert all("inspection_focus" in case and case["inspection_focus"] for case in cases)
