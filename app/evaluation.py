"""Evaluation utilities for application matching methods."""

# This module turns the matching functions into measurable evaluation results.
# It is separate from app/main.py so metrics can be reused by both web pages and
# command-line scripts.

from __future__ import annotations

import csv
import time
from functools import lru_cache
from pathlib import Path
from statistics import mean
from typing import Any, Callable, Mapping

from app.database import BASE_DIR, all_items, candidate_items, count_items
from app.matching import exact_match, name_only_match, reconcile

# ---------------------------------------------------------------------------
# Evaluation data files
# ---------------------------------------------------------------------------
# Labelled cases have expected IDs and support metrics such as precision, recall
# and MRR. Difficult cases are used for qualitative explanation inspection.
LABELLED_CASES_PATH = BASE_DIR / "data" / "labelled_test_cases.csv"
DIFFICULT_CASES_PATH = BASE_DIR / "data" / "difficult_cases.csv"
NO_MATCH = "NO_MATCH"


# ---------------------------------------------------------------------------
# Loading labelled and difficult cases
# ---------------------------------------------------------------------------
def load_csv_cases(path: Path) -> list[dict[str, str]]:
    """Load a CSV of evaluation cases as dictionaries."""
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_labelled_cases() -> list[dict[str, str]]:
    """Load cases where the correct match ID is known."""
    return load_csv_cases(LABELLED_CASES_PATH)


def load_difficult_cases() -> list[dict[str, str]]:
    return load_csv_cases(DIFFICULT_CASES_PATH)


def _query_from_case(row: Mapping[str, str]) -> dict[str, str]:
    return {
        "name": row.get("input_name", ""),
        "address": row.get("input_address", ""),
        "category": row.get("input_category", ""),
    }


def rank_of_expected(results: list[Mapping[str, Any]], expected_id: str) -> int | None:
    if expected_id == NO_MATCH:
        return None
    for index, result in enumerate(results, start=1):
        if str(result.get("id")) == expected_id:
            return index
    return None


def _predict_from_results(method_name: str, results: list[Mapping[str, Any]]) -> str | None:
    if not results:
        return None
    top = results[0]
    if method_name == "Exact match":
        return str(top.get("id")) if top.get("id") else None
    if method_name == "Name-only fuzzy":
        return str(top.get("id")) if float(top.get("overall_score", 0.0)) >= 0.55 else None
    # Multi-field method uses its own threshold label.
    return str(top.get("id")) if top.get("is_confident_match") else None


def _run_method(method_name: str, query: Mapping[str, str], candidates: list[Mapping[str, Any]], top_k: int) -> list[dict[str, Any]]:
    if method_name == "Exact match":
        return exact_match(query, candidates)
    if method_name == "Name-only fuzzy":
        return name_only_match(query, candidates, top_k=top_k)
    if method_name == "Multi-field":
        return reconcile(query, candidates, top_k=top_k)
    raise ValueError(f"Unknown method: {method_name}")


# ---------------------------------------------------------------------------
# Metric calculation
# ---------------------------------------------------------------------------
def evaluate_method(
    method_name: str,
    cases: list[Mapping[str, str]],
    candidates: list[Mapping[str, Any]] | None = None,
    top_k: int = 3,
    use_candidate_retrieval: bool = True,
) -> dict[str, Any]:
    tp = fp = fn = tn = 0
    top1_correct = 0
    topk_correct = 0
    reciprocal_ranks: list[float] = []
    latencies: list[float] = []
    details: list[dict[str, Any]] = []

    positive_cases = [case for case in cases if case.get("expected_match_id") != NO_MATCH]

    for row in cases:
        query = _query_from_case(row)
        expected = row.get("expected_match_id", "")
        start = time.perf_counter()
        candidate_pool = candidate_items(query) if use_candidate_retrieval else (candidates or all_items())
        results = _run_method(method_name, query, candidate_pool, top_k=top_k)
        elapsed_ms = (time.perf_counter() - start) * 1000
        latencies.append(elapsed_ms)

        predicted = _predict_from_results(method_name, results)
        top_id = str(results[0].get("id")) if results else None
        rank = rank_of_expected(results, expected)

        if expected == NO_MATCH:
            if predicted is None:
                tn += 1
            else:
                fp += 1
        else:
            if predicted == expected:
                tp += 1
            elif predicted is None:
                fn += 1
            else:
                fp += 1
                fn += 1

            if top_id == expected:
                top1_correct += 1
            if rank is not None and rank <= top_k:
                topk_correct += 1
                reciprocal_ranks.append(1 / rank)
            else:
                reciprocal_ranks.append(0.0)

        details.append(
            {
                "case_id": row.get("case_id"),
                "case_type": row.get("case_type", ""),
                "query": query,
                "expected_match_id": expected,
                "predicted_match_id": predicted or "NO_MATCH",
                "top_candidate_id": top_id or "NO_RESULT",
                "top_candidate_name": results[0].get("name") if results else "No result",
                "top_score": results[0].get("overall_score") if results else 0,
                "decision": results[0].get("decision", "No result") if results else "No result",
                "rank_of_expected": rank or "Not in top-k",
                "latency_ms": round(elapsed_ms, 3),
                "candidate_pool_size": len(candidate_pool),
                "correct_top1": top_id == expected if expected != NO_MATCH else predicted is None,
            }
        )

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    top1_accuracy = top1_correct / len(positive_cases) if positive_cases else 0.0
    topk_accuracy = topk_correct / len(positive_cases) if positive_cases else 0.0
    mrr = mean(reciprocal_ranks) if reciprocal_ranks else 0.0

    return {
        "method": method_name,
        "cases": len(cases),
        "candidate_retrieval": use_candidate_retrieval,
        "positive_cases": len(positive_cases),
        "negative_cases": len(cases) - len(positive_cases),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "top1_accuracy": round(top1_accuracy, 3),
        "topk_accuracy": round(topk_accuracy, 3),
        "mrr": round(mrr, 3),
        "average_latency_ms": round(mean(latencies), 3) if latencies else 0,
        "details": details,
    }


# ---------------------------------------------------------------------------
# Public evaluation functions used by /evaluation and scripts/evaluate_matching.py
# ---------------------------------------------------------------------------
@lru_cache(maxsize=8)
def evaluate_all(top_k: int = 3) -> dict[str, Any]:
    """Run all three matching methods over the labelled cases.

    The result is cached by top_k because the packaged labelled cases and
    reference database are static during a normal app run. Caching keeps the
    evaluation dashboard and automated tests responsive while preserving the
    same metric output.
    """
    cases = load_labelled_cases()
    methods = ["Exact match", "Name-only fuzzy", "Multi-field"]
    summaries = [evaluate_method(method, cases, None, top_k=top_k, use_candidate_retrieval=True) for method in methods]
    return {
        "top_k": top_k,
        "case_count": len(cases),
        "reference_item_count": count_items(),
        "summaries": summaries,
    }


@lru_cache(maxsize=8)
def inspect_difficult_cases(top_k: int = 3) -> list[dict[str, Any]]:
    """Run difficult examples and keep explanation text for qualitative review."""
    rows = load_difficult_cases()
    inspected: list[dict[str, Any]] = []
    for row in rows:
        query = _query_from_case(row)
        pool = candidate_items(query)
        results = reconcile(query, pool, top_k=top_k)
        top = results[0] if results else {}
        inspected.append(
            {
                "case_id": row.get("case_id"),
                "difficulty": row.get("difficulty"),
                "query": query,
                "expected_match_id": row.get("expected_match_id"),
                "top_candidate_id": top.get("id", "NO_RESULT"),
                "top_candidate_name": top.get("name", "No result"),
                "top_score": top.get("overall_score", 0),
                "decision": top.get("decision", "No result"),
                "reason": top.get("explanation", {}).get("reason", "No explanation"),
                "candidate_pool_size": len(pool),
                "inspection_focus": row.get("inspection_focus"),
            }
        )
    return inspected
