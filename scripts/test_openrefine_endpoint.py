"""Manual smoke test for the applcation OpenRefine-style endpoint.

Run this after starting the FastAPI server with:
    uvicorn app.main:app --reload

This script is intentionally separate from the automated pytest suite. It helps
students demonstrate that the OpenRefine-style endpoint is callable from an
external client process, not only from internal tests.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request

BASE_URL = "http://127.0.0.1:8000/openrefine"


def get_metadata() -> dict:
    """Fetch service metadata from GET /openrefine."""
    with urllib.request.urlopen(BASE_URL, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def post_batch_query() -> dict:
    """POST one batched query using an OpenRefine-style `queries` field."""
    queries = {
        "q0": {
            "query": "Wingstop Hougang Rivercourt",
            "properties": [
                {"id": "address", "v": "377 Hougang St 32"},
                {"id": "category", "v": "Fast Food"},
            ],
        }
    }
    encoded = urllib.parse.urlencode({"queries": json.dumps(queries)}).encode("utf-8")
    request = urllib.request.Request(BASE_URL, data=encoded, method="POST")
    request.add_header("Content-Type", "application/x-www-form-urlencoded")
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


if __name__ == "__main__":
    print("Fetching OpenRefine-style service metadata...")
    metadata = get_metadata()
    print(json.dumps(metadata, indent=2)[:1200])

    print("\nPosting example OpenRefine-style batch query...")
    result = post_batch_query()
    print(json.dumps(result, indent=2)[:2000])

    q0_results = result.get("q0", {}).get("result", [])
    if q0_results:
        top = q0_results[0]
        print("\nTop candidate:")
        print(f"ID: {top.get('id')}")
        print(f"Name: {top.get('name')}")
        print(f"Score: {top.get('score')}")
        print(f"Match: {top.get('match')}")
    else:
        print("\nNo candidates returned.")
