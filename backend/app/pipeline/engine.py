# Final evidence engine: combines fact checks, evidence matches, source
# credibility/diversity, freshness, ML content-pattern score → verdict.
from collections import Counter

from ..config import UNCERTAINTY_THRESHOLD

VERDICT_SCORES = {
    "REAL": 1.0,
    "MOSTLY REAL": 0.75,
    "MIXED / MISLEADING": 0.0,
    "MOSTLY FALSE": -0.75,
    "FALSE": -1.0,
    "UNVERIFIED": None,
    "INSUFFICIENT EVIDENCE": None,
}


def _claim_verdict(fact_checks: list, comparisons: list) -> tuple:
    """Return (verdict, confidence) for a single claim."""
    contradicted = sum(1 for c in comparisons if c["match"] == "CONTRADICTS")
    supported = sum(1 for c in comparisons if c["match"] == "SUPPORTS")
    # MENTIONS means an independent outlet reports the same claim without a
    # contradiction — weak corroboration, not proof, but it must count.
    mentions = sum(1 for c in comparisons if c["match"] == "MENTIONS")
    support_score = supported + mentions * 0.5
    top_cred = max((c.get("credibility", 0.0) for c in comparisons), default=0.0)

    rating_text = " ".join((fc.get("rating") or "").lower() for fc in fact_checks)
    if any(k in rating_text for k in ["false", "fake", "hoax", "misleading", "no evidence", "incorrect"]):
        return "CONTRADICTED", 0.9
    if any(k in rating_text for k in ["true", "correct", "accurate"]):
        return "SUPPORTED", 0.88

    if contradicted and contradicted > support_score and top_cred >= 0.5:
        return "CONTRADICTED", round(min(0.6 + 0.1 * contradicted + 0.2 * top_cred, 0.95), 2)
    # A claim is SUPPORTED only when sources explicitly back it — topically
    # related coverage without a shared predicate (MENTIONS) is not enough.
    if supported >= 2 and top_cred >= 0.5:
        return "SUPPORTED", round(min(0.55 + 0.1 * min(supported, 4) + 0.2 * top_cred, 0.95), 2)
    if supported >= 1 and support_score >= 2.0 and top_cred >= 0.5:
        return "SUPPORTED", round(min(0.55 + 0.1 * min(supported, 4) + 0.2 * top_cred, 0.95), 2)
    if supported and contradicted:
        return "MIXED", 0.55
    if supported >= 1 or support_score >= 1:
        return "PARTIALLY SUPPORTED", 0.5
    if mentions >= 2 and top_cred >= 0.5:
        return "PARTIALLY SUPPORTED", 0.5
    if contradicted and top_cred >= 0.45:
        return "CONTRADICTED", 0.55
    return "UNVERIFIED", 0.3


def final_assessment(claims_results: list, ml: dict, evidence_fresh: bool, fact_checks: list) -> dict:
    if not claims_results:
        return {
            "overall_verdict": "UNVERIFIED",
            "confidence": 0.3,
            "note": "No checkable factual claims could be extracted from the article.",
            "claims_analyzed": 0,
            "claim_verdicts": {},
        }

    verdicts = Counter(c["verdict"] for c in claims_results)
    total = max(len(claims_results), 1)
    contradicted = verdicts.get("CONTRADICTED", 0)
    supported = verdicts.get("SUPPORTED", 0) + verdicts.get("PARTIALLY SUPPORTED", 0)
    unverified = verdicts.get("UNVERIFIED", 0)

    fact_check_neg = any(any(k in (fc.get("rating") or "").lower() for k in ["false", "fake", "hoax", "misleading"]) for fc in fact_checks)

    if fact_check_neg and contradicted >= 1:
        verdict, confidence = "FALSE", 0.9
    elif contradicted >= max(2, total // 2):
        verdict, confidence = "MOSTLY FALSE", 0.8
    elif contradicted >= 1 and supported == 0:
        verdict, confidence = "MOSTLY FALSE", 0.65
    elif contradicted >= 1 and supported > 0:
        verdict, confidence = "MIXED / MISLEADING", 0.6
    elif supported >= 3 and contradicted == 0:
        verdict, confidence = "REAL", 0.8
    elif supported >= 2 and contradicted == 0:
        verdict, confidence = "MOSTLY REAL", 0.68
    elif supported >= 1 and contradicted == 0 and unverified == 0:
        verdict, confidence = "MOSTLY REAL", 0.6
    elif supported >= 1 and contradicted == 0:
        verdict, confidence = "MOSTLY REAL", 0.5
    elif unverified == total:
        verdict = "UNVERIFIED"
        confidence = 0.35 if evidence_fresh else 0.3
    else:
        verdict, confidence = "MIXED / MISLEADING", 0.5

    if verdict == "UNVERIFIED":
        note = "No reliable fact-checks or authoritative sources were found. The article cannot currently be verified."
    else:
        note = None

    # ML content-pattern score informs but does not override evidence.
    ml_adjustment = 0.0
    if ml and ml.get("fake_probability") is not None:
        ml_fake = ml["fake_probability"]
        if verdict in ("FALSE", "MOSTLY FALSE") and ml_fake > 0.6:
            ml_adjustment = 0.05
        elif verdict in ("REAL", "MOSTLY REAL") and ml_fake < 0.4:
            ml_adjustment = 0.05
    confidence = round(min(confidence + ml_adjustment, 0.97), 2)

    return {
        "overall_verdict": verdict,
        "confidence": confidence,
        "note": note,
        "claims_analyzed": total,
        "claim_verdicts": dict(verdicts),
    }
