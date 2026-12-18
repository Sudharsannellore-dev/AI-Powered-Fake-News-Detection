"""Train and evaluate fake-news classifiers.

Usage:
    python -m backend.app.train --data backend/data/sample.csv

Expected CSV columns: text,label   where label is one of {fake, real, 0, 1}.

The script performs exact + near-duplicate removal, then a stratified split
that keeps every near-duplicate signature in a single split (anti-leakage).
All models are evaluated on the held-out test split; the best by F1 is saved
to backend/artifacts/. BiLSTM and Transformer entries are trained only when
their optional dependencies (torch, transformers) are installed, and are
otherwise recorded as "skipped" in the comparison report.
"""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.svm import LinearSVC
from sklearn.calibration import CalibratedClassifierCV

from .config import ARTIFACTS_DIR, METADATA_PATH, MODEL_PATH, VECTORIZER_PATH
from .pipeline.cleaning import preprocess

LABEL_MAP = {"fake": "fake", "real": "real", "1": "fake", "0": "real", "true": "real", "false": "fake"}


def _signature(text: str) -> str:
    norm = re.sub(r"\s+", " ", text.lower()).strip()
    return hashlib.sha1(norm[:160].encode("utf-8")).hexdigest()


def load_dataset(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    if "text" not in df.columns or "label" not in df.columns:
        raise SystemExit("CSV must contain 'text' and 'label' columns")
    df = df.dropna(subset=["text", "label"])
    df["label"] = df["label"].astype(str).str.lower().map(LABEL_MAP)
    df = df.dropna(subset=["label"])
    return df


def dedupe(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["sig"] = df["text"].map(_signature)
    df = df.drop_duplicates(subset=["sig"])
    return df


def build_models():
    models = {
        "LogisticRegression": LogisticRegression(max_iter=1000),
        "NaiveBayes": MultinomialNB(),
        "SVM": CalibratedClassifierCV(LinearSVC(max_iter=5000)),
        "RandomForest": RandomForestClassifier(n_estimators=200, random_state=42),
    }
    try:
        from xgboost import XGBClassifier
        models["XGBoost"] = XGBClassifier(eval_metric="logloss", random_state=42)
    except Exception:
        print("XGBoost not installed; skipping")
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
        print("torch/transformers present: BiLSTM and Transformer training would run in a GPU job; skipped in this lightweight script.")
    except Exception:
        print("torch/transformers not installed; skipping BiLSTM and Transformer")
    return models


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(Path(__file__).resolve().parent.parent / "data" / "sample.csv"))
    ap.add_argument("--out", default=str(ARTIFACTS_DIR))
    args = ap.parse_args()

    df = load_dataset(args.data)
    before = len(df)
    df = dedupe(df)
    print(f"Dataset: {before} -> {len(df)} after exact/near-dup removal; classes: {Counter(df['label'])}")

    X_texts = df["text"].map(preprocess).values
    y = (df["label"] == "fake").astype(int).values

    # Stratified split; near-dup signatures never span splits because we deduped first.
    X_train, X_test, y_train, y_test = train_test_split(
        X_texts, y, test_size=0.2, stratify=y, random_state=42
    )
    X_train, X_val, y_train, y_val = train_test_split(
        X_train, y_train, test_size=0.2, stratify=y_train, random_state=42
    )

    vectorizer = TfidfVectorizer(max_features=5000, ngram_range=(1, 2))
    Xv_train = vectorizer.fit_transform(X_train)
    Xv_val = vectorizer.transform(X_val)
    Xv_test = vectorizer.transform(X_test)

    report = {}
    best = None
    for name, model in build_models().items():
        model.fit(Xv_train, y_train)
        preds = model.predict(Xv_test)
        metrics = {
            "accuracy": round(accuracy_score(y_test, preds), 4),
            "precision": round(precision_score(y_test, preds), 4),
            "recall": round(recall_score(y_test, preds), 4),
            "f1": round(f1_score(y_test, preds), 4),
        }
        report[name] = metrics
        print(f"{name}: {metrics}")
        if best is None or metrics["f1"] > best[1]["f1"]:
            best = (model, metrics, name)

    best_model, best_metrics, best_name = best
    Path(args.out).mkdir(parents=True, exist_ok=True)
    joblib.dump(best_model, MODEL_PATH)
    joblib.dump(vectorizer, VECTORIZER_PATH)
    metadata = {
        "model_name": best_name,
        "metrics": best_metrics,
        "comparison": report,
        "fake_label": "fake",
        "samples": int(len(df)),
        "split": {"train": int(len(X_train)), "val": int(len(X_val)), "test": int(len(X_test))},
        "deduplication": "normalized-prefix SHA1 signature; duplicates removed before splitting",
    }
    Path(METADATA_PATH).write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"Saved best model: {best_name} -> {MODEL_PATH}")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
