# Pipeline stage 5: feature extraction + stage 6: inference
import json
from pathlib import Path

import joblib
import numpy as np

from ..config import METADATA_PATH, MODEL_PATH, UNCERTAINTY_THRESHOLD, VECTORIZER_PATH
from .cleaning import preprocess


class ModelUnavailable(Exception):
    pass


_cache = {}


def _load():
    if _cache:
        return _cache
    try:
        _cache["model"] = joblib.load(MODEL_PATH)
        _cache["vectorizer"] = joblib.load(VECTORIZER_PATH)
        _cache["metadata"] = json.loads(Path(METADATA_PATH).read_text(encoding="utf-8")) if Path(METADATA_PATH).exists() else {}
        return _cache
    except FileNotFoundError:
        return None


def predict(text: str) -> dict:
    artifacts = _load()
    if artifacts is None:
        raise ModelUnavailable("No trained model found. Run training first (see backend/README.md).")
    clean_text = preprocess(text)
    vec = artifacts["vectorizer"].transform([clean_text])
    model = artifacts["model"]

    if hasattr(model, "predict_proba"):
        proba = model.predict_proba(vec)[0]
        classes = list(model.classes_)
        if "fake" in classes:
            fake_idx, real_idx = classes.index("fake"), classes.index("real")
        else:  # integer labels: 1 == fake, 0 == real (see train.py)
            fake_idx, real_idx = classes.index(1), classes.index(0)
        fake_p = float(proba[fake_idx])
        real_p = float(proba[real_idx])
    else:
        score = float(model.decision_function(vec)[0])
        fake_p = float(1 / (1 + np.exp(-score)))
        real_p = 1 - fake_p

    top = max(fake_p, real_p)
    verdict = "likely_fake" if fake_p >= real_p else "likely_real"
    if top < UNCERTAINTY_THRESHOLD:
        verdict = "uncertain"

    return {
        "prediction": verdict,
        "confidence": round(top, 4),
        "fake_probability": round(fake_p, 4),
        "real_probability": round(real_p, 4),
        "model": artifacts["metadata"].get("model_name", type(model).__name__),
    }


def explain(text: str, top_k: int = 8) -> list:
    artifacts = _load()
    if artifacts is None:
        return []
    model = artifacts["model"]
    vec = artifacts["vectorizer"]
    terms = vec.get_feature_names_out()
    clean_text = preprocess(text)
    tokens = [t for t in clean_text.split() if t in terms]
    if hasattr(model, "coef_"):
        coef = model.coef_[0]
        contrib = []
        for t in set(tokens):
            idx = list(terms).index(t)
            contrib.append({"term": t, "contribution": round(float(coef[idx]), 4)})
        contrib.sort(key=lambda c: abs(c["contribution"]), reverse=True)
        return contrib[:top_k]
    if hasattr(model, "feature_importances_"):
        imp = model.feature_importances_
        contrib = [{"term": t, "contribution": round(float(imp[list(terms).index(t)]), 4)} for t in set(tokens)]
        contrib.sort(key=lambda c: c["contribution"], reverse=True)
        return contrib[:top_k]
    return []
