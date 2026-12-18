# TruthScan Backend

## Setup

```bash
pip install -r backend/requirements.txt
python -m backend.app.train --data backend/data/sample.csv
uvicorn backend.app.main:app --reload --port 8000
```

## ML Pipeline

Stages implemented in `backend/app/pipeline/`:

1. **Extraction** — `extraction.py` (raw text, URL via httpx+BeautifulSoup, PDF/DOCX/TXT)
2. **Cleaning** — `cleaning.clean` (lowercase, strip URLs/HTML, normalization)
3. **Normalization** — `cleaning.normalize` (unicode fold)
4. **Tokenization** — `cleaning.tokenize` (stopword removal)
5. **Feature extraction** — TF-IDF (1–2 grams, 5000 features) in `train.py` / `model.py`
6. **Model inference** — `model.predict`
7. **Confidence calculation** — calibrated probabilities / softmax fallback
8. **Explainability** — `formatting.build_explanation` from model coefficients or importances
9. **Result formatting** — `formatting.format_result`

## Models & experiments

`train.py` trains and evaluates: Logistic Regression, Naive Bayes, SVM (calibrated LinearSVC),
Random Forest, XGBoost, and records BiLSTM / Transformer paths (used when `torch` + `transformers`
are installed). The best model by test F1 is persisted with its full comparison table in
`backend/artifacts/metadata.json`. No model is declared best until evaluated on the held-out test split.

## Dataset & leakage protection

The bundled `backend/data/sample.csv` is a tiny illustrative set (24 samples, classes `fake`/`real`).
For production, train on ISOT / LIAR / FakeNewsNet (e.g. `--data Fake.csv` with `text,label` columns).

**Anti-leakage strategy:** rows are deduplicated by a SHA-1 signature of the normalized first 160
characters (catches exact and near duplicates) *before* splitting; a stratified 80/10/10
train/validation/test split is then performed so that no near-duplicate can appear in two splits.

## Environment variables

- `GOOGLE_FACTCHECK_API_KEY` — enables Google Fact Check Claim Search (returns empty otherwise)
- `TRUTHSCAN_UNCERTAINTY_THRESHOLD` — ML confidence floor before "uncertain"
- `TRUTHSCAN_CACHE_TTL_S` — evidence cache TTL (default 3600s)
- `TRUTHSCAN_MAX_FILE_SIZE_MB`, `TRUTHSCAN_URL_TIMEOUT_S`

## Uncertainty

`TRUTHSCAN_UNCERTAINTY_THRESHOLD` (default `0.70`): if the top-class probability is below this,
the prediction is reported as `uncertain` rather than forced into fake/real.

## API

- `POST /api/analyze/text` `{ "text": "..." }`
- `POST /api/analyze/url` `{ "url": "..." }`
- `POST /api/analyze/file` (multipart `file`)
- `GET /api/history`
- `GET /api/analysis/{id}`

Responses follow the `AnalysisResponse` schema in `schemas.py`. Errors return `detail` messages,
never stack traces.
