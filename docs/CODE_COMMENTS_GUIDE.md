# Project code comments guide

This version of the application includes section-level comments in the Python,
HTML and CSS source files. The comments are intended to help a marker or future
maintainer understand how the system is organised.

## Most important commented files

- `app/main.py` explains the FastAPI routes and how browser pages connect to the
  matching engine.
- `app/database.py` explains the SQLite schema, seeding process and candidate
  retrieval.
- `app/matching.py` explains normalisation, fuzzy similarity, threshold handling,
  the exact/name-only baselines and the multi-field score.
- `app/evaluation.py` explains labelled evaluation, ranking metrics and difficult
  case inspection.
- `app/templates/*.html` include comments identifying the purpose of each page
  section.
- `app/static/style.css` includes comments identifying the layout and visual
  styling sections.
- `tests/*.py` include comments describing what each automated test proves.

The comments do not change the app behaviour. They only make the implementation
easier to explain in the report and demonstration.
