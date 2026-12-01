"""Explainable multi-field matching for application."""

# This module contains the core project contribution: explainable, weighted
# multi-field matching plus two baselines for comparison.

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any, Mapping

# RapidFuzz provides fast token-based fuzzy matching. A fallback is included so
# the app can still run in restricted environments, although RapidFuzz is better.
try:
    from rapidfuzz import fuzz
except Exception:  # pragma: no cover - fallback only
    fuzz = None

# ---------------------------------------------------------------------------
# Scoring weights and decision thresholds
# ---------------------------------------------------------------------------
# The proposed method is intentionally transparent: the final score is a visible
# weighted combination of name, address and category evidence.
NAME_WEIGHT = 0.45
ADDRESS_WEIGHT = 0.35
CATEGORY_WEIGHT = 0.20
DEFAULT_TOP_K = 5
STRONG_MATCH_THRESHOLD = 0.80
POSSIBLE_MATCH_THRESHOLD = 0.55

# Common Singapore/address abbreviations. This allows inputs like "FC" or
# "St" to match records containing "Food Centre" or "Street".
ABBREVIATIONS = {
    "fc": "food centre",
    "hc": "hawker centre",
    "mhc": "market and hawker centre",
    "mk": "market",
    "ctr": "centre",
    "ctre": "centre",
    "mkt": "market",
    "rd": "road",
    "st": "street",
    "ave": "avenue",
    "av": "avenue",
    "pkwy": "parkway",
    "blk": "block",
    "lor": "lorong",
    "tpy": "toa payoh",
    "amk": "ang mo kio",
    "bt": "bukit",
    "oar": "old airport road",
}

# Generic location words are not strong evidence by themselves. They are used
# to avoid over-rewarding two addresses that only share common terms.
GENERIC_ADDRESS_TOKENS = {
    "food", "centre", "center", "market", "street", "road", "avenue", "complex",
    "stall", "house", "court", "village", "central", "place", "block", "lorong"
}

# Category groups treat related labels as partial matches. This prevents small
# label differences such as "restaurant" versus "cafe" from being zero evidence.
CATEGORY_GROUPS = {
    "hawker centre": {"hawker centre", "food centre", "hc", "fc", "food village"},
    "market and hawker centre": {"market and hawker centre", "market hawker centre", "mhc", "market and food centre", "market food centre"},
    "market": {"market", "mk"},
    "food stall": {"food stall", "hawker stall", "seafood stall", "noodle stall", "chicken rice stall"},
    "restaurant": {"restaurant", "seafood restaurant", "cafe", "bakery", "dessert shop"},
}


# ---------------------------------------------------------------------------
# Normalisation helpers
# ---------------------------------------------------------------------------
def normalize_text(value: Any) -> str:
    """Lowercase, remove accents, strip punctuation and collapse whitespace."""
    if value is None:
        return ""
    text = str(value).strip().lower()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def expand_abbreviations(text: str) -> str:
    """Expand short Singapore food-centre and address abbreviations."""
    tokens: list[str] = []
    for token in text.split():
        replacement = ABBREVIATIONS.get(token, token)
        tokens.extend(replacement.split())
    return re.sub(r"\s+", " ", " ".join(tokens)).strip()


def normalize_address(value: Any) -> str:
    """Normalise addresses and expand common abbreviations used in the dataset."""
    return expand_abbreviations(normalize_text(value))


def normalize_category(value: Any) -> str:
    """Normalise centre-type/category labels such as HC, MHC and MK."""
    return expand_abbreviations(normalize_text(value))


# ---------------------------------------------------------------------------
# Similarity functions
# ---------------------------------------------------------------------------
def similarity(left: Any, right: Any) -> float:
    """Return token-aware similarity between 0 and 1."""
    a = expand_abbreviations(normalize_text(left))
    b = expand_abbreviations(normalize_text(right))
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if fuzz is not None:
        return fuzz.token_set_ratio(a, b) / 100
    return SequenceMatcher(None, a, b).ratio()


def address_similarity(left: Any, right: Any) -> float:
    """Address similarity with abbreviation expansion and a penalty for different distinctive tokens."""
    a = normalize_address(left)
    b = normalize_address(right)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if fuzz is not None:
        token_score = fuzz.token_set_ratio(a, b) / 100
    else:
        token_score = SequenceMatcher(None, a, b).ratio()
    sequence_score = SequenceMatcher(None, a, b).ratio()
    score = (0.55 * token_score) + (0.45 * sequence_score)

    a_distinct = set(a.split()) - GENERIC_ADDRESS_TOKENS
    b_distinct = set(b.split()) - GENERIC_ADDRESS_TOKENS
    if a_distinct and b_distinct and not (a_distinct & b_distinct):
        score = min(score, 0.35)
    return score


def category_similarity(left: Any, right: Any) -> float:
    """Return exact, grouped or approximate category similarity."""
    a = normalize_category(left)
    b = normalize_category(right)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    for group in CATEGORY_GROUPS.values():
        if a in group and b in group:
            return 0.75
    return similarity(a, b) * 0.6


# ---------------------------------------------------------------------------
# User-facing confidence and threshold labels
# ---------------------------------------------------------------------------
def confidence_label(score: float) -> str:
    """Return a short confidence label used for CSS styling."""
    if score >= STRONG_MATCH_THRESHOLD:
        return "High"
    if score >= POSSIBLE_MATCH_THRESHOLD:
        return "Medium"
    return "Low"


def match_decision(score: float) -> str:
    """Return a clearer threshold label for user-facing interpretation."""
    if score >= STRONG_MATCH_THRESHOLD:
        return "Strong match"
    if score >= POSSIBLE_MATCH_THRESHOLD:
        return "Possible match"
    return "No strong match"


def decision_reason(score: float) -> str:
    """Explain what the threshold decision means for manual review."""
    if score >= STRONG_MATCH_THRESHOLD:
        return "The score is above the strong-match threshold and can be reviewed as a likely match."
    if score >= POSSIBLE_MATCH_THRESHOLD:
        return "The score is above the possible-match threshold but should be checked carefully."
    return "The score is below the possible-match threshold; this should not be accepted without manual review."


# ---------------------------------------------------------------------------
# Explanation and final scoring
# ---------------------------------------------------------------------------
def active_weighted_score(
    query: Mapping[str, Any],
    name_score: float,
    address_score: float,
    category_score: float,
) -> tuple[float, float, dict[str, float]]:
    """Return an evidence-adjusted weighted score.

    Earlier versions used the fixed 45/35/20 weighting even when address or
    category were blank. That made missing-field cases too conservative because
    a strong name-only query could be capped by the missing address/category
    weights. This function keeps the same designed field priorities but
    redistributes weight only across fields that the user actually supplied.

    The returned tuple contains:
    1. final score after normalising over supplied evidence,
    2. evidence coverage using the original 45/35/20 weights,
    3. effective weights actually used for this query.
    """
    supplied_weights = {
        "name": NAME_WEIGHT if normalize_text(query.get("name", "")) else 0.0,
        "address": ADDRESS_WEIGHT if normalize_text(query.get("address", "")) else 0.0,
        "category": CATEGORY_WEIGHT if normalize_text(query.get("category", "")) else 0.0,
    }
    coverage = sum(supplied_weights.values())

    if coverage == 0:
        return 0.0, 0.0, {"name": 0.0, "address": 0.0, "category": 0.0}

    raw_score = (
        supplied_weights["name"] * name_score
        + supplied_weights["address"] * address_score
        + supplied_weights["category"] * category_score
    )
    effective_weights = {
        field: round(weight / coverage, 3) if weight else 0.0
        for field, weight in supplied_weights.items()
    }
    return raw_score / coverage, coverage, effective_weights


def build_reason(name_score: float, address_score: float, category_score: float, coverage: float) -> str:
    """Convert numeric field scores into readable explanation text."""
    reasons: list[str] = []
    if name_score >= 0.80:
        reasons.append("strong name similarity")
    elif name_score >= 0.55:
        reasons.append("partial name similarity")
    elif name_score > 0:
        reasons.append("weak name similarity")
    else:
        reasons.append("no name evidence")

    if address_score >= 0.80:
        reasons.append("strong address similarity")
    elif address_score >= 0.55:
        reasons.append("partial address similarity")
    elif address_score > 0:
        reasons.append("weak address similarity")
    else:
        reasons.append("no address evidence")

    if category_score >= 0.95:
        reasons.append("category matches")
    elif category_score >= 0.60:
        reasons.append("category is related")
    elif category_score > 0:
        reasons.append("weak category similarity")
    else:
        reasons.append("no category evidence")

    if coverage < 0.50:
        reasons.append("low evidence coverage because several input fields are blank")
    elif coverage < 1.0:
        reasons.append("some input fields are missing")

    return "; ".join(reasons) + "."


def score_candidate(query: Mapping[str, Any], candidate: Mapping[str, Any]) -> dict[str, Any]:
    """Score one candidate against one query and return a full explanation object."""
    query_name = query.get("name", "")
    query_address = query.get("address", "")
    query_category = query.get("category", "")

    name_score = similarity(query_name, candidate.get("name", ""))
    addr_score = address_similarity(query_address, candidate.get("address", ""))
    cat_score = category_similarity(query_category, candidate.get("category", ""))

    # Evidence-adjusted weighted score. The base project weights remain
    # 45/35/20, but blank input fields are not treated as zero similarity.
    # Instead, weight is normalised over the fields supplied by the user. This
    # makes missing-field cases less unfair while still recording low evidence
    # coverage for cautious manual review.
    score, coverage, effective_weights = active_weighted_score(
        query, name_score, addr_score, cat_score
    )

    decision = match_decision(score)
    explanation = {
        "name_similarity": round(name_score, 3),
        "address_similarity": round(addr_score, 3),
        "category_match": round(cat_score, 3),
        "base_weights": {
            "name": NAME_WEIGHT,
            "address": ADDRESS_WEIGHT,
            "category": CATEGORY_WEIGHT,
        },
        "effective_weights": effective_weights,
        # Retained for compatibility with older templates/tests that expect the
        # key `weights`. It now shows the effective weights used for this query.
        "weights": effective_weights,
        "thresholds": {
            "strong_match": STRONG_MATCH_THRESHOLD,
            "possible_match": POSSIBLE_MATCH_THRESHOLD,
        },
        "evidence_coverage": round(coverage, 3),
        "reason": build_reason(name_score, addr_score, cat_score, coverage),
        "decision_reason": decision_reason(score),
    }

    return {
        "id": candidate.get("id"),
        "name": candidate.get("name"),
        "address": candidate.get("address"),
        "category": candidate.get("category"),
        "source": candidate.get("source"),
        "external_id": candidate.get("external_id"),
        "overall_score": round(score, 3),
        "confidence": confidence_label(score),
        "decision": decision,
        "is_confident_match": score >= POSSIBLE_MATCH_THRESHOLD,
        "explanation": explanation,
    }


# ---------------------------------------------------------------------------
# The three matching methods used in the app/evaluation
# ---------------------------------------------------------------------------
def reconcile(query: Mapping[str, Any], candidates: list[Mapping[str, Any]], top_k: int = DEFAULT_TOP_K) -> list[dict[str, Any]]:
    """Proposed multi-field method: score every candidate and return top-k."""
    top_k = max(1, min(int(top_k or DEFAULT_TOP_K), 20))
    scored = [score_candidate(query, c) for c in candidates]
    scored.sort(key=lambda item: item["overall_score"], reverse=True)
    return scored[:top_k]


def exact_match(query: Mapping[str, Any], candidates: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Strict baseline: only returns records with exactly matching normalized names."""
    q_name = normalize_text(query.get("name", ""))
    matches = []
    for candidate in candidates:
        if q_name and q_name == normalize_text(candidate.get("name", "")):
            matches.append(score_candidate(query, candidate))
    return matches


def name_only_match(query: Mapping[str, Any], candidates: list[Mapping[str, Any]], top_k: int = DEFAULT_TOP_K) -> list[dict[str, Any]]:
    """Name-only fuzzy baseline. Score is raw name similarity, not the weighted contribution."""
    top_k = max(1, min(int(top_k or DEFAULT_TOP_K), 20))
    scored = []
    for candidate in candidates:
        name_score = similarity(query.get("name", ""), candidate.get("name", ""))
        item = {
            "id": candidate.get("id"),
            "name": candidate.get("name"),
            "address": candidate.get("address"),
            "category": candidate.get("category"),
            "overall_score": round(name_score, 3),
            "confidence": confidence_label(name_score),
            "decision": match_decision(name_score),
            "name_similarity": round(name_score, 3),
        }
        scored.append(item)
    scored.sort(key=lambda item: item["overall_score"], reverse=True)
    return scored[:top_k]
