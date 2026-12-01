"""FastAPI application entry point for application.

This file connects the user interface, database layer, matching engine and
evaluation module. It defines both browser routes, which render HTML pages, and
JSON API routes, which expose the same reconciliation functionality for testing
or future OpenRefine-style integration.
"""
from __future__ import annotations

# FastAPI provides routing, form handling and request/response objects.
from fastapi import FastAPI, Form, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
import json
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

# Database helpers keep SQL/SQLite code outside this routing file.
from app.database import candidate_items, count_items, ensure_database, get_item, list_items
# Evaluation helpers calculate labelled metrics and difficult-case inspection.
from app.evaluation import evaluate_all, inspect_difficult_cases, load_labelled_cases
# Matching helpers implement the three methods used in the application.
from app.matching import exact_match, name_only_match, reconcile
# OpenRefine helpers adapt internal results into a reconciliation-client format.
from app.openrefine import (
    property_suggestions,
    reconcile_openrefine_batch,
    reconcile_openrefine_query,
    service_metadata,
    type_suggestions,
)
# Second dataset helpers demonstrate reconciling an external query dataset.
from app.second_dataset import combined_csv_text, load_second_dataset, reconcile_second_dataset


# ---------------------------------------------------------------------------
# FastAPI application setup
# ---------------------------------------------------------------------------
# The metadata below appears in the automatically generated /docs page. This is
# useful for demonstrating that the project is API-driven, not only a static UI.
app = FastAPI(
    title="Reconciliation Project",
    description="Explainable multi-field reconciliation API backed by a Singapore HPB F&B outlet SQLite database.",
    version="3.0.0",
)

# OpenRefine runs in a browser-based interface on a different local port.
# CORS is therefore enabled so that OpenRefine can contact this local
# reconciliation service from http://127.0.0.1:3333 or similar origins.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount CSS and other static assets under /static so HTML templates can style
# the pages without hard-coding CSS into each template.
app.mount("/static", StaticFiles(directory="app/static"), name="static")

# Jinja2 is used to render the browser pages. The backend calculates results,
# then injects Python dictionaries/lists into these HTML templates.
templates = Jinja2Templates(directory="app/templates")


# ---------------------------------------------------------------------------
# API request model
# ---------------------------------------------------------------------------
class ReconcileRequest(BaseModel):
    """Input schema for the JSON reconciliation endpoint.

    The browser form receives the same fields, but this Pydantic model gives the
    JSON API validation rules. It keeps name mandatory because a reconciliation
    query with no name is usually too broad to be meaningful.
    """

    name: str = Field(..., min_length=1, description="Entity name to reconcile")
    address: str = Field("", description="Optional address/location field")
    category: str = Field("", description="Optional category/type field")
    top_k: int = Field(5, ge=1, le=20, description="Number of candidates to return")


# ---------------------------------------------------------------------------
# Application lifecycle and simple health check
# ---------------------------------------------------------------------------
@app.on_event("startup")
def startup() -> None:
    """Ensure SQLite is available before the first request is handled."""
    ensure_database()


@app.get("/health")
def health() -> dict[str, str | int]:
    """Return a small status response for checking app/database availability."""
    ensure_database()
    return {"status": "ok", "items": count_items()}


# ---------------------------------------------------------------------------
# Main reconciliation page
# ---------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
def home(request: Request) -> HTMLResponse:
    """Render the empty reconciliation form.

    At this stage there are no results yet. The default query object is still
    passed to the template so that the same template can also redisplay the
    user's inputs after a POST request.
    """
    ensure_database()
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "query": {"name": "", "address": "", "category": "", "top_k": 5},
            "results": None,
            "baseline": None,
            "database_count": count_items(),
        },
    )


@app.post("/reconcile", response_class=HTMLResponse)
def reconcile_form(
    request: Request,
    name: str = Form(...),
    address: str = Form(""),
    category: str = Form(""),
    top_k: int = Form(5),
) -> HTMLResponse:
    """Handle form submission from the browser reconciliation page.

    Flow:
    1. Build a query dictionary from the user input.
    2. Retrieve a manageable pool of candidates from SQLite.
    3. Run the proposed multi-field method for the main ranked results.
    4. Run exact and name-only fuzzy baselines for comparison.
    5. Send all outputs back to index.html for display.
    """
    ensure_database()
    query = {"name": name, "address": address, "category": category}
    candidates = candidate_items(query)
    results = reconcile(query, candidates, top_k=top_k)
    baseline = {
        "exact": exact_match(query, candidates),
        "name_only": name_only_match(query, candidates, top_k=top_k),
    }
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "query": {"name": name, "address": address, "category": category, "top_k": top_k},
            "results": results,
            "baseline": baseline,
            "database_count": count_items(),
        },
    )


@app.post("/api/reconcile")
def reconcile_api(payload: ReconcileRequest) -> dict[str, object]:
    """Return reconciliation results as JSON.

    This endpoint proves that the matching engine is not locked to the browser
    UI. It can be called by scripts, API clients, tests or future OpenRefine-like
    request handlers.
    """
    ensure_database()
    query = payload.model_dump(exclude={"top_k"})
    candidates = candidate_items(query)
    results = reconcile(query, candidates, top_k=payload.top_k)
    best = results[0] if results else None
    return {
        "query": query,
        "top_k": payload.top_k,
        "result_count": len(results),
        "best_match_decision": best.get("decision") if best else "No result",
        "results": results,
        "baselines": {
            "exact": exact_match(query, candidates),
            "name_only": name_only_match(query, candidates, top_k=payload.top_k),
        },
    }


# ---------------------------------------------------------------------------
# Database browsing pages and APIs
# ---------------------------------------------------------------------------
@app.get("/items", response_class=HTMLResponse)
def browse_items(
    request: Request,
    search: str = Query(""),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> HTMLResponse:
    """Render a searchable table of reference records.

    This page is included for transparency: users can see what data the matching
    engine is searching against instead of treating the reference database as a
    hidden black box.
    """
    ensure_database()
    items = list_items(limit=limit, offset=offset, search=search or None)
    total = count_items(search or None)
    return templates.TemplateResponse(
        "items.html",
        {
            "request": request,
            "items": items,
            "search": search,
            "limit": limit,
            "offset": offset,
            "total": total,
        },
    )


@app.get("/api/items")
def items_api(
    search: str = Query(""),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> dict[str, object]:
    """Return reference database rows as JSON for debugging/testing."""
    ensure_database()
    return {
        "total": count_items(search or None),
        "limit": limit,
        "offset": offset,
        "items": list_items(limit=limit, offset=offset, search=search or None),
    }


@app.get("/api/items/{item_id}")
def item_api(item_id: str) -> dict[str, object]:
    """Return one reference item by its internal project ID."""
    item = get_item(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return item


# ---------------------------------------------------------------------------
# Evaluation and dataset pages
# ---------------------------------------------------------------------------
@app.get("/evaluation", response_class=HTMLResponse)
def evaluation_page(request: Request, top_k: int = Query(3, ge=1, le=10)) -> HTMLResponse:
    """Render the built-in evaluation dashboard.

    The page calculates metrics live from the labelled cases so the evaluation
    is part of the app, not only a manually written report table.
    """
    ensure_database()
    evaluation = evaluate_all(top_k=top_k)
    difficult_cases = inspect_difficult_cases(top_k=top_k)
    labelled_cases = load_labelled_cases()
    return templates.TemplateResponse(
        "evaluation.html",
        {
            "request": request,
            "evaluation": evaluation,
            "difficult_cases": difficult_cases,
            "labelled_cases": labelled_cases,
        },
    )


@app.get("/api/evaluation")
def evaluation_api(top_k: int = Query(3, ge=1, le=10)) -> dict[str, object]:
    """Return the same evaluation results as JSON."""
    ensure_database()
    return {
        "evaluation": evaluate_all(top_k=top_k),
        "difficult_cases": inspect_difficult_cases(top_k=top_k),
    }


@app.get("/dataset", response_class=HTMLResponse)
def dataset_page(request: Request) -> HTMLResponse:
    """Render the dataset justification page used in the report."""
    ensure_database()
    return templates.TemplateResponse(
        "dataset.html",
        {
            "request": request,
            "database_count": count_items(),
            "labelled_case_count": len(load_labelled_cases()),
        },
    )

# ---------------------------------------------------------------------------
# OpenRefine-style reconciliation routes
# ---------------------------------------------------------------------------
def _jsonp_or_json(data: dict, callback: str | None = None):
    """Return JSON normally, or JSONP when OpenRefine supplies a callback.

    Some OpenRefine/client setups call reconciliation services from browser
    JavaScript and may include a `callback` query parameter. Returning
    `callback({...});` makes the endpoint tolerant of those setups while normal
    JSON remains available for modern clients, curl and tests.
    """
    if callback:
        return Response(
            content=f"{callback}({json.dumps(data, ensure_ascii=False)});",
            media_type="application/javascript",
        )
    return data

@app.get("/openrefine-help", response_class=HTMLResponse)
def openrefine_help_page(request: Request) -> HTMLResponse:
    """Explain how to call the minimal OpenRefine-style endpoint.

    This page is included as project evidence: it documents the API entry point
    a reconciliation client would use and gives an example request shape.
    """
    return templates.TemplateResponse("openrefine.html", {"request": request})


@app.get("/openrefine")
def openrefine_get(
    queries: str | None = Query(None),
    query: str | None = Query(None),
    callback: str | None = Query(None),
    top_k: int = Query(5, ge=1, le=20),
):
    """Return metadata or handle GET-based reconciliation calls.

    OpenRefine normally reads the service manifest with GET. Some clients also
    send reconciliation batches as GET parameters, so this route supports both.
    When a `callback` parameter is supplied, the response is returned as JSONP.
    """
    ensure_database()
    if queries:
        return _jsonp_or_json(reconcile_openrefine_batch(queries, top_k=top_k), callback)
    if query:
        return _jsonp_or_json(reconcile_openrefine_query({"query": query}, top_k=top_k), callback)
    return _jsonp_or_json(service_metadata(), callback)


@app.post("/openrefine")
async def openrefine_reconcile(request: Request):
    """Accept OpenRefine-style reconciliation POST requests.

    Supported request forms:
    1. A form field named `queries` containing a JSON object of batched queries.
    2. A JSON body containing `queries`.
    3. A JSON body containing a single `query` object.

    This flexibility makes the endpoint easy to test manually while preserving
    the important reconciliation-service behaviour required by the project.
    """
    ensure_database()
    content_type = request.headers.get("content-type", "")
    top_k = 5
    callback = None

    if "application/json" in content_type:
        payload = await request.json()
        callback = payload.get("callback")
        if "top_k" in payload:
            top_k = int(payload.get("top_k") or 5)
        if "queries" in payload:
            return _jsonp_or_json(reconcile_openrefine_batch(payload["queries"], top_k=top_k), callback)
        if "query" in payload:
            return _jsonp_or_json(reconcile_openrefine_query(payload, top_k=top_k), callback)
        return _jsonp_or_json(reconcile_openrefine_batch(payload, top_k=top_k), callback)

    form = await request.form()
    if "top_k" in form:
        top_k = int(form.get("top_k") or 5)
    callback = str(form.get("callback", "") or "") or None
    if "queries" in form:
        return _jsonp_or_json(reconcile_openrefine_batch(str(form["queries"]), top_k=top_k), callback)
    if "query" in form:
        return _jsonp_or_json(reconcile_openrefine_query({"query": str(form["query"])}, top_k=top_k), callback)
    return _jsonp_or_json(service_metadata(), callback)


@app.get("/openrefine/suggest/type")
def openrefine_suggest_type(prefix: str = Query(""), callback: str | None = Query(None)):
    """Return type suggestions advertised by the service manifest."""
    return _jsonp_or_json(type_suggestions(prefix), callback)


@app.get("/openrefine/suggest/property")
def openrefine_suggest_property(prefix: str = Query(""), callback: str | None = Query(None)):
    """Return property suggestions for address/category column mapping."""
    return _jsonp_or_json(property_suggestions(prefix), callback)


# Alias under /api for users who look for all JSON services there.
@app.get("/api/openrefine")
def openrefine_metadata_api() -> dict[str, object]:
    ensure_database()
    return service_metadata()


# ---------------------------------------------------------------------------
# Second dataset reconciliation client and export routes
# ---------------------------------------------------------------------------
@app.get("/client-demo", response_class=HTMLResponse)
def client_demo_page(request: Request, limit: int = Query(30, ge=1, le=100)) -> HTMLResponse:
    """Reconcile a separate query dataset and display the combined output."""
    ensure_database()
    rows = reconcile_second_dataset(top_k=3, limit=limit)
    return templates.TemplateResponse(
        "client_demo.html",
        {
            "request": request,
            "rows": rows,
            "second_dataset_count": len(load_second_dataset()),
        },
    )


@app.get("/api/client-demo")
def client_demo_api(limit: int = Query(30, ge=1, le=100)) -> dict[str, object]:
    """Return second-dataset reconciliation results as JSON."""
    ensure_database()
    rows = reconcile_second_dataset(top_k=3, limit=limit)
    return {"count": len(rows), "rows": rows}


@app.get("/export/reconciled.csv", response_class=PlainTextResponse)
def export_reconciled_csv() -> PlainTextResponse:
    """Export the combined second-dataset reconciliation output as CSV."""
    ensure_database()
    csv_text = combined_csv_text()
    return PlainTextResponse(
        csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=project_reconciled_output.csv"},
    )

