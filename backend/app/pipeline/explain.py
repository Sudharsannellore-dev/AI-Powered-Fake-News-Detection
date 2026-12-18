# Explainable AI (XAI) module.
# Builds a human-readable explanation of WHY the pipeline produced its
# verdict, strictly from actual analysis results (claims, evidence, ML
# content-pattern score, TF-IDF feature contributions). No LLM, no invented
# sources, no fabricated numbers.
import re
from typing import Optional

from . import model

SENSATIONAL_TERMS = [
    "breaking", "shocking", "bombshell", "explosive", "outrageous", "mind-blowing",
    "you won't believe", "viral", "scandal", "secret", "exposed", "stunning",
    "massive", "chaos", "panic", "alert", "urgent", "exclusive", "leaked",
]
ABSOLUTE_TERMS = [
    "100%", "guaranteed", "guarantee", "proven", "always", "never", "miracle",
    "magic", "certain", "undeniable", "cures", "instantly", "zero risk", "foolproof",
]
SUPPORTIVE_TERMS = [
    "according to", "official report", "confirmed", "reuters", "associated press",
    "ap news", "government", "ministry", "police said", "pib", "briefing",
]

VERDICT_LABEL = {
    "REAL": "REAL",
    "MOSTLY REAL": "MOSTLY REAL",
    "MIXED / MISLEADING": "MISLEADING",
    "MOSTLY FALSE": "MOSTLY FALSE",
    "FALSE": "FAKE",
    "UNVERIFIED": "UNVERIFIED",
    "INSUFFICIENT EVIDENCE": "UNVERIFIED",
}

RISK_LEVEL = {
    "REAL": "Low",
    "MOSTLY REAL": "Low",
    "MIXED / MISLEADING": "Medium",
    "MOSTLY FALSE": "High",
    "FALSE": "High",
    "UNVERIFIED": "Unknown",
    "INSUFFICIENT EVIDENCE": "Unknown",
}


def _tag_term(term: str) -> str:
    low = term.lower()
    if any(s in low for s in SENSATIONAL_TERMS):
        return "sensational language"
    if any(a in low for a in ABSOLUTE_TERMS):
        return "absolute claim"
    if any(s in low for s in SUPPORTIVE_TERMS):
        return "supporting indicator"
    return "influential word/phrase"


def _language_indicators(text: str) -> dict:
    low = text.lower()
    found_sensational = sorted({s for s in SENSATIONAL_TERMS if s in low})
    found_absolute = sorted({a for a in ABSOLUTE_TERMS if a in low})
    found_supportive = sorted({s for s in SUPPORTIVE_TERMS if s in low})
    exclamations = len(re.findall(r"!", text))
    all_caps = sorted({w for w in re.findall(r"\b[A-Z]{4,}\b", text) if w not in {"REAL", "FALSE", "FAKE"}})
    return {
        "sensational_terms": found_sensational,
        "absolute_claims": found_absolute,
        "supportive_phrases": found_supportive,
        "exclamation_marks": exclamations,
        "all_caps_words": all_caps[:8],
    }


def _map_claim_verdict(verdict: str) -> str:
    return {
        "SUPPORTED": "Supported",
        "PARTIALLY SUPPORTED": "Partially supported",
        "CONTRADICTED": "Contradicted",
        "MIXED": "Mixed",
        "UNVERIFIED": "Unclear",
    }.get(verdict, "Unclear")


def _evidence_groups(claims_results: list, fact_checks: list) -> dict:
    supporting, contradicting, unclear = [], [], []
    seen = set()

    def add(bucket, e, claim):
        key = e.get("url") or f"{e.get('source')}|{e.get('title')}"
        if key in seen:
            return
        seen.add(key)
        bucket.append({
            "source": e.get("source"),
            "headline": e.get("title"),
            "url": e.get("url"),
            "summary": f"Rated as {e.get('match', 'NEUTRAL').lower()} by the claim-evidence comparison."
                       if e.get("match") in ("SUPPORTS", "CONTRADICTS")
                       else "Mentions the claim topic but does not clearly confirm or refute it.",
            "claim": claim,
        })

    for c in claims_results:
        for e in c.get("evidence", []):
            if e.get("match") == "SUPPORTS":
                add(supporting, e, c["claim"])
            elif e.get("match") == "CONTRADICTS":
                add(contradicting, e, c["claim"])
            else:
                add(unclear, e, c["claim"])

    for fc in fact_checks:
        key = fc.get("url")
        if key and key not in seen:
            seen.add(key)
            rating = (fc.get("rating") or "").lower()
            bucket = supporting if any(k in rating for k in ("true", "correct", "accurate")) else (
                contradicting if any(k in rating for k in ("false", "fake", "hoax", "misleading", "incorrect")) else unclear)
            bucket.append({
                "source": fc.get("publisher"),
                "headline": fc.get("title") or fc.get("claimReviewed"),
                "url": fc.get("url"),
                "summary": f"Fact-check rating: {fc.get('rating')}.",
                "claim": fc.get("claimReviewed"),
            })

    return {
        "supporting": supporting[:6],
        "contradicting": contradicting[:6],
        "unclear": unclear[:6],
    }


def _credibility(source_quality: dict, evidence: dict) -> dict:
    total = source_quality.get("total_sources", 0)
    independent = source_quality.get("independent", 0)
    avg = source_quality.get("avg_credibility", 0)
    if total == 0:
        level = "No sources assessed"
    elif avg >= 0.8 and independent >= 2:
        level = "High overall credibility"
    elif avg >= 0.6:
        level = "Moderate overall credibility"
    else:
        level = "Low overall credibility"
    return {
        "total_sources": total,
        "independent_sources": independent,
        "average_credibility": avg,
        "assessment": level,
        "note": source_quality.get("note", ""),
    }


def _reasons(verdict: str, claims_results: list, fact_checks: list, primary, ml: dict, lang: dict, engine_assessment: dict) -> list:
    reasons = []
    contradicted = sum(1 for c in claims_results if c["verdict"] == "CONTRADICTED")
    supported = sum(1 for c in claims_results if c["verdict"] in ("SUPPORTED", "PARTIALLY SUPPORTED"))
    unverified = sum(1 for c in claims_results if c["verdict"] == "UNVERIFIED")
    mixed = sum(1 for c in claims_results if c["verdict"] == "MIXED")
    low_cred_contradictions = sum(
        1 for c in claims_results for e in c.get("evidence", [])
        if e.get("match") == "CONTRADICTS" and (e.get("credibility") or 0) >= 0.8
    )

    fact_check_false = any(any(k in (fc.get("rating") or "").lower() for k in ("false", "fake", "hoax", "misleading")) for fc in fact_checks)

    if fact_check_false:
        reasons.append("Existing independent fact-checks rate the core claim as false or misleading.")
    if contradicted:
        reasons.append(f"{contradicted} claim(s) conflict with retrieved evidence from reliable sources." if low_cred_contradictions else f"{contradicted} claim(s) could not be matched to supporting coverage and are contradicted by retrieved evidence.")
    if mixed:
        reasons.append(f"{mixed} claim(s) are contradicted by some sources while others leave them unconfirmed, making the presentation mixed or misleading.")
    if unverified:
        reasons.append(f"{unverified} important claim(s) could not be independently verified against authoritative sources.")
    if lang["sensational_terms"]:
        reasons.append(f"The article contains strong sensational language (found: {', '.join(lang['sensational_terms'][:4])}).")
    if lang["absolute_claims"]:
        reasons.append(f"The article uses absolute or guaranteed claims (found: {', '.join(lang['absolute_claims'][:4])}), a common misinformation indicator.")
    if not primary:
        reasons.append("No primary or official source was found for the main claim.")
    if supported and verdict in ("REAL", "MOSTLY REAL"):
        reasons.append(f"{supported} claim(s) are supported across multiple high-credibility sources with {sum(1 for c in claims_results if c['verdict'] == 'SUPPORTED')} fully verified.")
    if supported and verdict in ("MIXED / MISLEADING", "MOSTLY FALSE", "FALSE"):
        reasons.append(f"{supported} claim(s) are supported, but this does not outweigh the contradicted or unverified claims.")
    if (ml.get("fake_probability") or 0) > 0.7:
        reasons.append(f"The content-pattern model flagged highly misinformation-like phrasing ({round(ml['fake_probability'] * 100)}%).")
    elif (ml.get("fake_probability") or 0) < 0.3:
        reasons.append(f"The content-pattern model found little misinformation-like phrasing ({round((ml.get('fake_probability') or 0) * 100)}%).")
    if not reasons:
        reasons.append("No strong signals were detected in either direction; the evidence is limited.")
    return reasons[:6]


def build(extracted: dict, claims_results: list, fact_checks: list, primary: list, ml: dict, source_quality: dict, engine_assessment: dict) -> dict:
    text = extracted.get("text") or ""
    verdict = engine_assessment.get("overall_verdict", "UNVERIFIED")
    confidence = engine_assessment.get("confidence", 0.0) or 0.0
    lang = _language_indicators(text)
    evidence = _evidence_groups(claims_results, fact_checks)
    credibility = _credibility(source_quality, evidence)

    suspicious = [
        {"claim": c["claim"], "verdict": c["verdict"], "reason": _claim_reason(c)}
        for c in claims_results if c["verdict"] in ("CONTRADICTED", "MIXED")
    ]

    claim_analysis = [
        {"claim": c["claim"], "status": _map_claim_verdict(c["verdict"]), "confidence": round((c.get("confidence") or 0) * 100)}
        for c in claims_results
    ]

    important_factors = []
    seen_terms = set()
    for f in model.explain(text, top_k=8):
        t = f["term"]
        if t in seen_terms:
            continue
        seen_terms.add(t)
        important_factors.append({"term": t, "tag": _tag_term(t)})
    for s in lang["sensational_terms"][:3]:
        if s not in seen_terms:
            seen_terms.add(s)
            important_factors.append({"term": s, "tag": "sensational language"})
    for a in lang["absolute_claims"][:3]:
        if a not in seen_terms:
            seen_terms.add(a)
            important_factors.append({"term": a, "tag": "absolute claim"})
    for s in lang["supportive_phrases"][:3]:
        if s not in seen_terms:
            seen_terms.add(s)
            important_factors.append({"term": s, "tag": "supporting indicator"})
    important_factors = important_factors[:10]

    reasons = _reasons(verdict, claims_results, fact_checks, primary, ml, lang, engine_assessment)

    no_evidence = (source_quality.get("total_sources", 0) == 0) and not fact_checks
    if verdict in ("UNVERIFIED", "INSUFFICIENT EVIDENCE") or no_evidence:
        final_summary = (
            "Insufficient evidence to determine the claim. "
            "Not enough reliable evidence was found to confidently verify this claim."
        )
    else:
        label = VERDICT_LABEL.get(verdict, verdict)
        top = []
        for r in reasons[:2]:
            top.append(r[0].lower() + r[1:].rstrip("."))
        joined = "; while ".join(top) if len(top) == 2 else (top[0] if top else "the available evidence")
        final_summary = (
            f"TruthScan classified this article as {label} because {joined}. "
            f"The analysis found {len(suspicious)} suspicious claim(s) and {len(lang['sensational_terms'])} sensational term(s)."
        )

    return {
        "verdict": VERDICT_LABEL.get(verdict, verdict),
        "raw_verdict": verdict,
        "confidence_pct": round(confidence * 100),
        "risk_level": RISK_LEVEL.get(verdict, "Unknown"),
        "reasons": reasons,
        "important_factors": important_factors,
        "suspicious_claims": suspicious,
        "claim_analysis": claim_analysis,
        "evidence": evidence,
        "source_credibility": credibility,
        "language_indicators": lang,
        "final_summary": final_summary,
    }


def _claim_reason(c: dict) -> str:
    contradicting = [e.get("source") for e in c.get("evidence", []) if e.get("match") == "CONTRADICTS"]
    if contradicting:
        return f"Contradicted by {', '.join(sorted({s for s in contradicting if s})[:2])}."
    return "No independent confirmation was found for this claim."
