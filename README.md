# EntityBridge — Explainable Multi-Field Reconciliation API

A data reconciliation service that identifies likely matches between inconsistent records and a reference database. Built as a computer science final-year project (CM3070, template CM3010 — Reconciliation Service for a Dataset), EntityBridge demonstrates entity resolution, backend API development, transparent scoring and empirical evaluation using a Singapore food and beverage (F&B) use case.

## Features

- Browser-based reconciliation and ranked candidate results.
- Approximate matching using outlet name, address and category.
- Evidence-adjusted weighting for incomplete queries, with field-level scores, decision labels and evidence coverage.
- SQLite candidate retrieval, JSON API and interactive Swagger documentation.
- OpenRefine reconciliation adapter supporting service metadata and batched requests.
- Second query dataset reconciliation and combined CSV export.
- Evaluation dashboard, baseline comparison, difficult-case inspection, scaling experiments and automated tests.

## Architecture

```mermaid
flowchart TD
    A[Browser UI] --> C[FastAPI]
    B[OpenRefine / JSON client] --> C
    C --> D[SQLite candidate retrieval]
    D --> E[Multi-field matching engine]
    E --> F[Ranked results and explanations]
    F --> A
    F --> B
    F --> G[CSV export]
    H[Labelled cases] --> I[Evaluation harness]
    I --> D
    I --> E
    I --> J[Metrics and reports]
```

**Stack:** Python, FastAPI, SQLite, RapidFuzz, Jinja2, HTML/CSS, Uvicorn and pytest.

## Matching method

The engine normalises query text, retrieves likely candidates using database tokens, calculates field similarities and ranks candidates by weighted score. The base weights are 45% name, 35% address and 20% category. Missing query fields are excluded from the weighted average; evidence coverage records how much of the original weighting was available. A high similarity score based on limited evidence should still receive human review.

The thresholds are 0.80 for a strong match and 0.55 for a possible match. These are heuristic scores, not calibrated probabilities.

## Getting started

Use Python 3.10 or later. Run commands from the repository root.

```bash
python -m venv .venv
```

Activate on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

On macOS/Linux:

```bash
source .venv/bin/activate
```

Install dependencies, rebuild the database and launch the application:

```bash
python -m pip install -r requirements.txt
python scripts/seed_database.py
python -m uvicorn app.main:app --reload
```

Visit **http://127.0.0.1:8000/**.

| Page | Purpose |
|---|---|
| `/` | Reconcile an individual record |
| `/items` | Browse reference data |
| `/evaluation` | Compare matching methods |
| `/dataset` | Dataset context and quality |
| `/client-demo` | Reconcile the second query dataset |
| `/export/reconciled.csv` | Download combined results |
| `/openrefine-help` | OpenRefine integration guide |
| `/docs` | Interactive API documentation |

### Example query

Name: `Wingstop Hougang Rivercourt`  
Address: `377 Hougang St 32`  
Category: `Fast Food`

Expected first candidate: `Wingstop - Hougang Rivercourt` (`HPB0002`).

Try the JSON API using the interactive `/docs` page, with `POST /api/reconcile` and this request body:

```json
{
  "name": "Wingstop Hougang Rivercourt",
  "address": "377 Hougang St 32",
  "category": "Fast Food",
  "top_k": 5
}
```

## Dataset and provenance

The project uses a packaged 1,500-record working dataset based on the schema of the Singapore Health Promotion Board's [Healthier Dining Partners – F&B Partners dataset](https://data.gov.sg/datasets/d_c475b9170c08f90580f4041bffd51639/view). The packaged data are not independently verified here as an exact official extract. Source metadata are in `data/dataset_source.json`.

The small CSV files are retained for offline reproducibility: `reference_items.csv`, the source-shaped sample, 150 constructed labelled cases, 12 difficult cases and a 30-row controlled query dataset. The generated SQLite database is excluded from Git and rebuilt by the seed script. Check the underlying data and redistribution terms before publishing.

For fresh official data, consult the source page above. The existing importer also supports a remote fetch:

```bash
python scripts/import_hpb_healthier_dining.py --remote --limit 2500
```

Run that command in a separate working copy: it overwrites the mapped reference CSV and rebuilds the database. Existing evaluation labels and reports refer to the original packaged dataset; regenerate and validate labels before evaluating a different reference dataset. Remote fetching depends on the upstream API and has not been verified in this packaging pass.

## OpenRefine integration

1. Start EntityBridge locally and launch OpenRefine.
2. Import `data/second_query_dataset.csv` into OpenRefine.
3. Select the query-name column and choose Reconcile → Start reconciling → Add Standard Service.
4. Enter `http://127.0.0.1:8000/openrefine` and map address and category as supporting properties where applicable.
5. Run reconciliation and inspect candidate results.

See [the detailed guide](docs/HOW_TO_USE_WITH_OPENREFINE.md). The submitted final report contains screenshots of the tested local client workflow; this package does not claim full optional API compliance. The HTTP integration tests were rerun during packaging, not the desktop client workflow.

## Evaluation

The original controlled evaluation contains 125 positive and 25 negative cases. It compares exact matching, name-only fuzzy matching and multi-field matching. Ranking accuracy and MRR are measured on positive cases.

| Method | Precision | Recall | F1 | Top-1 | Top-3 | MRR |
|---|---:|---:|---:|---:|---:|---:|
| Exact match | 1.000 | 0.720 | 0.837 | 0.720 | 0.720 | 0.720 |
| Name-only fuzzy | 0.944 | 0.944 | 0.944 | 0.944 | 0.976 | 0.959 |
| Multi-field | 0.968 | 0.968 | 0.968 | 0.968 | 0.992 | 0.980 |

![Reported evaluation comparison](reports/model_comparison.png)

These are the original reported results, preserved in `reports/evaluation_summary.csv`, not freshly measured benchmarks. The multi-field approach improved ranking and F1 in the controlled benchmark. The labels are derived from the reference records rather than independently annotated external data.

The original scaling experiment measured average retrieval plus scoring time of 89.892 ms, 295.445 ms and 319.315 ms on 1,500, 6,000 and 12,000 rows respectively, using duplicated records. These are controlled measurements, not production throughput claims.

Reproduce the experiments and run tests:

```bash
python scripts/evaluate_matching.py
python scripts/stress_test_candidate_retrieval.py
python -m pytest -q
```

With the server running, the endpoint smoke test can be executed separately:

```bash
python scripts/test_openrefine_endpoint.py
```

The portfolio copy passed all 21 tests in the packaging environment. That environment used installed dependencies rather than a fresh installation of the pinned requirements.

## Repository structure

```text
app/          FastAPI, database, matching, evaluation, OpenRefine adapter and UI
data/        Small CSV datasets and source metadata
docs/        Integration and code guides
reports/     Original evaluation results and comparison chart
scripts/     Data import, database setup, evaluation and stress testing
tests/       Automated tests
```

## Limitations and future work

- Validate against independently collected and annotated datasets.
- Calibrate weights and acceptance thresholds on a separate validation set.
- Evaluate explanation usefulness with users, rather than only inspecting explanation output.
- Compare learned matching methods and test on other domains.
- Improve production security and deployment configuration; the existing CORS/JSONP configuration is intended for local demonstrations.

This repository presents the original academic implementation. It is not a hosted production service. No new software licence has been assigned; confirm coursework and third-party data redistribution permissions before making the repository public.
