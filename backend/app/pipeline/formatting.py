# Pipeline stages 8-9: explainability + formatting
from .model import explain


def build_explanation(text: str, prediction: str) -> list:
    factors = explain(text)
    if not factors:
        return [{
            "factor": "insufficient_signal",
            "detail": "The model could not extract strong lexical signals for this article.",
        }]
    if prediction == "uncertain":
        return [{
            "factor": "low_confidence",
            "detail": "The model's top-class probability fell below the configured uncertainty threshold, so the article is reported as uncertain.",
        }] + [
            {"factor": f["term"], "detail": f"contributes {f['contribution']:+.3f} to the fake class score"}
            for f in factors
        ]
    return [
        {"factor": f["term"], "detail": f"contributes {f['contribution']:+.3f} to the fake class score"}
        for f in factors
    ]


def format_result(prediction: dict, metadata: dict, explanation: list) -> dict:
    return {
        "prediction": prediction["prediction"],
        "confidence": prediction["confidence"],
        "fake_probability": prediction["fake_probability"],
        "real_probability": prediction["real_probability"],
        "model": prediction["model"],
        "explanation": explanation,
        "article_metadata": metadata,
    }
