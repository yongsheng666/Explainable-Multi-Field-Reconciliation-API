# How to use project with OpenRefine

This guide explains how to test the project reconciliation service from OpenRefine. It is included as evidence that the application is intended to be used as a reconciliation API, not only as a browser form.

## 1. What this demonstrates

The project brief asks for an API that can be called by a reconciliation client, ideally OpenRefine. The application provides a minimal OpenRefine-style endpoint:

```text
http://127.0.0.1:8000/openrefine
```

This endpoint supports:

- `GET /openrefine` for service metadata.
- `POST /openrefine` for reconciliation queries.
- Batched `queries` input in the style used by reconciliation clients.
- Candidate responses containing `id`, `name`, `score`, `match`, `type`, and score features.

The implementation is intentionally minimal. It does not implement every optional feature in the W3C/OpenRefine reconciliation API, but it is enough to demonstrate that the application can act as a reconciliation service.

## 2. Files to use

Use this file as the external query dataset in OpenRefine:

```text
data/second_query_dataset.csv
```

Recommended columns:

| Column | Purpose |
|---|---|
| `query_name` | Main text column to reconcile |
| `query_address` | Additional address evidence |
| `query_category` | Additional category evidence |
| `expected_match_id` | Used later to check whether the returned match is correct |

The reference database used by the service is:

```text
data/project.db
```

The reference records are loaded from:

```text
data/reference_items.csv
```

## 3. Start the application server

From the project folder, run:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python scripts/seed_database.py
uvicorn app.main:app --reload
```

Keep the terminal open. The server should show something like:

```text
Uvicorn running on http://127.0.0.1:8000
```

Check these pages in the browser:

```text
http://127.0.0.1:8000
http://127.0.0.1:8000/openrefine
http://127.0.0.1:8000/openrefine-help
```

If `http://127.0.0.1:8000/openrefine` returns JSON metadata, the service is running.

## 4. Import the query dataset into OpenRefine

1. Open OpenRefine.
2. Create a new project.
3. Choose **This Computer**.
4. Select:

```text
data/second_query_dataset.csv
```

5. Click **Next**.
6. Check that columns such as `query_name`, `query_address`, and `query_category` appear correctly.
7. Click **Create Project**.

## 5. Add the project as a reconciliation service

1. In OpenRefine, open the drop-down menu for the `query_name` column.
2. Choose:

```text
Reconcile > Start reconciling...
```

3. Click **Add Standard Service**.
4. Enter:

```text
http://127.0.0.1:8000/openrefine
```

5. Confirm the service.
6. The service should appear as ** Singapore F&B Reconciliation**.

## 6. Run reconciliation

1. Select the project reconciliation service.
2. Reconcile the `query_name` column.
3. Where OpenRefine allows additional properties, map:

| OpenRefine column | project property |
|---|---|
| `query_address` | `address` |
| `query_category` | `category` |

4. Start reconciliation.

OpenRefine should call the application  `/openrefine` endpoint and display candidate matches from the SQLite reference database.

## 7. What to capture as evidence

Capture screenshots for the report or appendix.

| Screenshot | What it proves |
|---|---|
| Application server running in terminal | Shows the API server is active |
| `GET /openrefine` metadata in browser | Shows the reconciliation metadata endpoint works |
| OpenRefine project created from `second_query_dataset.csv` | Shows a separate query dataset is used |
| Add Standard Service screen with `http://127.0.0.1:8000/openrefine` | Shows OpenRefine is being connected to application |
| Reconciliation candidate results in OpenRefine | Shows the client calls the API and receives matches |
| Accepted or selected matches | Shows records can be reconciled |
| Exported OpenRefine project  `/export/reconciled.csv` | Shows a combined dataset can be produced |

## 8. How to test the endpoint without OpenRefine

You can also test the OpenRefine-style endpoint from FastAPI docs:

```text
http://127.0.0.1:8000/docs
```

Or test it using this Python command from the project folder:

```bash
python scripts/test_openrefine_endpoint.py
```

Expected behaviour:

- the metadata request returns the service name;
- the batch request returns a result list;
- each candidate includes an ID, name, score, match flag, and feature scores.

## 9. Example batch query

This is the type of query sent to the `/openrefine` endpoint:

```json
{
  "q0": {
    "query": "Wingstop Hougang Rivercourt",
    "properties": [
      {"id": "address", "v": "377 Hougang St 32"},
      {"id": "category", "v": "Fast Food"}
    ]
  }
}
```

Expected type of response:

```json
{
  "q0": {
    "result": [
      {
        "id": "HPB0002",
        "name": "Wingstop - Hougang Rivercourt",
        "type": [
          {"id": "/food/outlet", "name": "Singapore F&B Outlet"}
        ],
        "score": 0.936,
        "match": true,
        "features": [
          {"id": "name_similarity", "value": 0.857},
          {"id": "address_similarity", "value": 1.0},
          {"id": "category_match", "value": 1.0},
          {"id": "decision", "value": "Strong match"}
        ]
      }
    ]
  }
}
```

## 10. Limitations to state honestly

The endpoint is OpenRefine-style and minimal. It is suitable for project demonstration and local integration testing, but it is not a complete implementation of every optional part of the reconciliation specification.

Current limitations:

- It focuses on reconciliation queries, not all optional suggest/preview services.
- It uses local `127.0.0.1`, so OpenRefine must run on the same machine.
- It exposes a local demonstration identifier space rather than a public persistent URI namespace.


