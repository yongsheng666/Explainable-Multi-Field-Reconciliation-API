"""Minimal OpenRefine-compatible reconciliation helpers for application.

This module adapts the project internal matching output into the W3C/OpenRefine
reconciliation response shape. It intentionally implements only the core service
features needed for this project: service metadata, batched reconciliation,
simple type/property suggestions and conversion of reconciliation scores into
OpenRefine-style candidate objects.
"""
from __future__ import annotations

import json
from typing import Any, Mapping

from app.database import candidate_items, count_items
from app.matching import reconcile

SERVICE_NAME = "Singapore F&B Reconciliation"
IDENTIFIER_SPACE = "https://project.local/id/"
SCHEMA_SPACE = "https://project.local/schema/"
DEFAULT_TYPE_ID = "/food/outlet"
DEFAULT_TYPE_NAME = "Singapore F&B Outlet"

# The local service URL is used in the manifest so OpenRefine can discover
# optional helper endpoints. It is intentionally localhost-based because this is
# a local coursework/demo system rather than a public hosted API.
LOCAL_SERVICE_URL = "http://127.0.0.1:8000/openrefine"


def service_metadata() -> dict[str, Any]:
    """Return service metadata in the style expected by OpenRefine.

    OpenRefine reads this metadata when the user clicks "Add Standard Service".
    The required fields are the protocol version, service name, identifier space
    and schema space. Optional fields are included only where they are supported
    by this project.
    """
    return {
        "versions": ["0.2"],
        "name": SERVICE_NAME,
        "identifierSpace": IDENTIFIER_SPACE,
        "schemaSpace": SCHEMA_SPACE,
        "defaultTypes": [{"id": DEFAULT_TYPE_ID, "name": DEFAULT_TYPE_NAME}],
        "documentation": "http://127.0.0.1:8000/openrefine-help",
        "batchSize": 10,
        "view": {"url": "http://127.0.0.1:8000/api/items/{{id}}"},
        # Suggestions are implemented below so OpenRefine can discover the
        # generic type and the address/category properties during setup.
        "suggest": {
            "type": {"service_url": LOCAL_SERVICE_URL, "service_path": "/suggest/type"},
            "property": {"service_url": LOCAL_SERVICE_URL, "service_path": "/suggest/property"},
        },
        "entity_count": count_items(),
    }


def type_suggestions(prefix: str = "") -> dict[str, list[dict[str, str]]]:
    """Return the single type supported by this reconciliation service."""
    text = (prefix or "").lower()
    option = {"id": DEFAULT_TYPE_ID, "name": DEFAULT_TYPE_NAME}
    if not text or text in DEFAULT_TYPE_NAME.lower() or text in "food outlet singapore fnb":
        return {"result": [option]}
    return {"result": []}


def property_suggestions(prefix: str = "") -> dict[str, list[dict[str, str]]]:
    """Return properties that can be mapped from OpenRefine columns.

    These properties let the user bind additional OpenRefine columns, such as an
    address column or category column, to the reconciliation query.
    """
    options = [
        {"id": "address", "name": "Address"},
        {"id": "category", "name": "Category"},
    ]
    text = (prefix or "").lower().strip()
    if text:
        options = [item for item in options if text in item["name"].lower() or text in item["id"].lower()]
    return {"result": options}


def _property_value_to_text(value: Any) -> str:
    """Convert OpenRefine property values into plain strings.

    OpenRefine can send property values in several shapes depending on the
    version and whether the request comes from the UI, a script, or a manual
    API call. This helper is deliberately defensive so that unexpected but
    harmless shapes do not cause HTTP 500 errors during OpenRefine setup.

    Supported examples:
    - "377 Hougang St 32"
    - {"v": "377 Hougang St 32"}
    - {"value": "377 Hougang St 32"}
    - {"name": "377 Hougang St 32"}
    - [{"v": "377 Hougang St 32"}]
    """
    if value is None:
        return ""

    if isinstance(value, list):
        return " ".join(_property_value_to_text(item) for item in value if item is not None).strip()

    if isinstance(value, Mapping):
        for key in ("v", "value", "str", "name", "label", "id"):
            if key in value and value[key] is not None:
                return _property_value_to_text(value[key])
        return ""

    return str(value).strip()


def _properties_to_query(query_obj: Mapping[str, Any] | str | Any) -> dict[str, str]:
    """Convert an OpenRefine query object into application input fields.

    OpenRefine usually sends a dictionary with a main `query` string and optional
    `properties`. During type guessing, some clients can send a bare string or a
    slightly different object shape. This function accepts those variants instead
    of raising an exception, which prevents OpenRefine from seeing HTTP 500.
    """
    if not isinstance(query_obj, Mapping):
        return {"name": str(query_obj or ""), "address": "", "category": ""}

    query = {
        "name": str(query_obj.get("query", "") or query_obj.get("name", "")),
        "address": "",
        "category": "",
    }

    raw_properties = query_obj.get("properties", []) or []
    if isinstance(raw_properties, Mapping):
        # Some clients send properties as an object keyed by property id instead
        # of a list. Convert that shape into a list of property dictionaries.
        raw_properties = [
            {"pid": key, "v": value} for key, value in raw_properties.items()
        ]

    for prop in raw_properties:
        if not isinstance(prop, Mapping):
            continue
        prop_id = str(prop.get("pid") or prop.get("id") or prop.get("property") or "").lower()
        value = _property_value_to_text(prop.get("v") if "v" in prop else prop.get("value"))
        if prop_id in {"address", "outlet_address", "location"}:
            query["address"] = value
        elif prop_id in {"category", "type", "fnb_setting", "dining_concept"}:
            query["category"] = value

    # Direct keys are supported to make manual testing and Swagger examples easy.
    query["address"] = str(query_obj.get("address", query["address"]) or query["address"])
    query["category"] = str(query_obj.get("category", query["category"]) or query["category"])
    return query


def to_openrefine_result(result: Mapping[str, Any]) -> dict[str, Any]:
    """Convert one internal reconciliation result to an OpenRefine candidate."""
    score = float(result.get("overall_score", 0.0) or 0.0)
    explanation = result.get("explanation", {}) or {}
    return {
        "id": result.get("id"),
        "name": result.get("name"),
        "type": [{"id": DEFAULT_TYPE_ID, "name": DEFAULT_TYPE_NAME}],
        "score": round(score, 3),
        "match": bool(result.get("is_confident_match")) and score >= 0.80,
        # The API specification permits matching features. These make the score
        # more explainable when inspected by scripts or debugging tools.
        "features": [
            {"id": "name_similarity", "value": explanation.get("name_similarity")},
            {"id": "address_similarity", "value": explanation.get("address_similarity")},
            {"id": "category_match", "value": explanation.get("category_match")},
            {"id": "decision", "value": result.get("decision")},
        ],
    }


def reconcile_openrefine_query(query_obj: Mapping[str, Any] | str | Any, top_k: int = 5) -> dict[str, Any]:
    """Run one OpenRefine-style query and return candidates.

    The function never intentionally raises for malformed client input. If the
    query is empty or odd-shaped, it returns an empty result list rather than an
    HTTP 500. This is important because OpenRefine may send probing requests
    while adding or guessing the service.
    """
    query = _properties_to_query(query_obj)
    if not query.get("name", "").strip():
        return {"result": []}

    candidates = candidate_items(query)
    results = reconcile(query, candidates, top_k=top_k)
    return {"result": [to_openrefine_result(result) for result in results]}


def reconcile_openrefine_batch(queries: Mapping[str, Any] | str | Any, top_k: int = 5) -> dict[str, Any]:
    """Run a batch of OpenRefine queries.

    OpenRefine usually sends `queries` as a JSON-encoded form field. This helper
    accepts a decoded mapping, a JSON string, or a single raw value. Invalid JSON
    is handled safely by returning an empty batch result.
    """
    if isinstance(queries, str):
        try:
            queries = json.loads(queries)
        except json.JSONDecodeError:
            # Treat a raw string as a single query rather than failing with 500.
            queries = {"q0": {"query": queries}}

    if isinstance(queries, Mapping):
        return {
            str(key): reconcile_openrefine_query(value, top_k=top_k)
            for key, value in queries.items()
        }

    # Last-resort fallback for unexpected shapes.
    return {"q0": reconcile_openrefine_query(queries, top_k=top_k)}
