# Deterministic post-analysis reasoning: builds the human-readable verdict
# explanation strictly from intermediate results (never generic text).
import re
from typing import List, Optional

NUM = re.compile(r"[₹$€£]?\s?\d[\d,]*\.?\d*\s?(%|percent|crore|lakh|million|billion|thousand|kg|km)?", re.I)


def find_numeric_conflicts(claims_results: list) -> list:
    """If a contradicted claim contains a number that appears nowhere in
    supporting evidence titles, surface it as a numeric discrepancy."""
    out = []
    for c in claims_results:
        claim_nums = {m.group(0).strip() for m in NUM.finditer(c["claim"])}
        if not claim_nums:
            continue
        evidence_nums = set()
        for e in c.get("evidence", []):
            evidence_nums.update(m.group(0).strip() for m in NUM.finditer((e.get("title") or "")))
        if c["verdict"] in ("CONTRADICTED", "MIXED") and claim_nums and not (claim_nums & evidence_nums):
            out.append({
                "claim": c["claim"],
                "claimed": sorted(claim_nums),
                "found_in_evidence": sorted(evidence_nums) or "none",
                "note": "The claim's figures do not appear in the evidence used to evaluate it.",
            })
    return out


def executive_summary(claims_results: list, overall: str) -> str:
    counts = {}
    for c in claims_results:
        counts[c["verdict"]] = counts.get(c["verdict"], 0) + 1
    parts = ", ".join(f"{n} {v.lower()}" for v, n in sorted(counts.items(), key=lambda x: -x[1]))
    return f"{len(claims_results)} claim(s) were investigated by evidence: {parts}. Overall assessment: {overall}."


def reasoning(claims_results: list, fact_checks: list, source_quality: dict, ml: dict, overall: str) -> dict:
    major = []
    supporting_top = []
    contradicting_top = []
    missing = []
    for c in claims_results:
        for e in c.get("evidence", []):
            if e["match"] == "CONTRADICTS" and e["credibility"] >= 0.8:
                contradicting_top.append({"claim": c["claim"], "source": e["source"], "title": e["title"], "url": e["url"]})
            if e["match"] == "SUPPORTS" and e["credibility"] >= 0.8:
                supporting_top.append({"claim": c["claim"], "source": e["source"], "title": e["title"], "url": e["url"]})
        if c["verdict"] == "UNVERIFIED":
            missing.append(c["claim"])

    if fact_checks:
        major.append(f"{len(fact_checks)} existing fact-check(s) were found for the submitted claims.")
    else:
        major.append("No matching fact-checks were found; verification relies on news coverage and primary sources.")
    if contradicting_top:
        major.append(f"{len(contradicting_top)} high-credibility source(s) contradict at least one claim.")
    if supporting_top:
        major.append(f"{len(supporting_top)} high-credibility source(s) support at least one claim.")
    if missing:
        major.append(f"{len(missing)} claim(s) could not be verified against authoritative sources.")

    return {
        "major_findings": major,
        "strongest_supporting": supporting_top[:5],
        "strongest_contradicting": contradicting_top[:5],
        "missing_evidence": missing,
        "source_quality_summary": source_quality.get("note", ""),
        "ml_role": f"Content-pattern analysis ({ml.get('model', 'ML model')}) scored {round((ml.get('fake_probability') or 0) * 100)}% misinformation-like language; it informed but did not override evidence.",
        "final_statement": _final_statement(overall),
    }


def _final_statement(overall: str) -> str:
    return {
        "FALSE": "The available evidence contradicts the central claims of this article.",
        "MOSTLY FALSE": "Most of the investigated claims are contradicted or lack credible support.",
        "MIXED / MISLEADING": "Some claims are supported while others are contradicted or unverified.",
        "MOSTLY REAL": "Most investigated claims are supported by available evidence, with minor gaps.",
        "REAL": "The investigated claims are supported by available high-credibility evidence.",
        "UNVERIFIED": "No reliable evidence was found to confirm or refute the central claims at this time.",
    }.get(overall, "The evidence could not produce a definitive assessment.")


def paragraphs(claims_results: list, fact_checks: list, source_quality: dict, ml: dict, overall: str, confidence: float) -> list:
    out = []
    total = len(claims_results)
    counts = {}
    for c in claims_results:
        counts[c["verdict"]] = counts.get(c["verdict"], 0) + 1
    out.append(f"TruthScan investigated {total} factual claim{'s' if total != 1 else ''} extracted from the article. "
               + " ".join(f"{n} assessed as {v.lower()}." for v, n in sorted(counts.items(), key=lambda x: -x[1])))

    contradictions = [c for c in claims_results if c["verdict"] == "CONTRADICTED"]
    supported = [c for c in claims_results if c["verdict"] in ("SUPPORTED", "PARTIALLY SUPPORTED")]
    unverified = [c for c in claims_results if c["verdict"] == "UNVERIFIED"]
    if contradictions:
        out.append(f"{len(contradictions)} claim(s) are contradicted by retrieved evidence, including from "
                   + ", ".join(sorted({e['source'] for c in contradictions for e in c.get('evidence', []) if e['match'] == 'CONTRADICTS'}))[:2]
                   + ". These sources were weighted more heavily where they represent primary or official reporting.")
    if supported:
        out.append(f"{len(supported)} claim(s) are supported by retrievable coverage. Supporting evidence was cross-checked for independence rather than raw URL counts.")
    if unverified:
        out.append(f"{len(unverified)} claim(s) could not be confirmed or contradicted with reliable, citable evidence. Those claims are reported as unverified rather than false.")
    if fact_checks:
        out.append(f"{len(fact_checks)} existing fact-check(s) matched the article's claims. Their ratings were treated as weighed evidence, not as automatic truth.")
    if source_quality.get("total_sources", 0) == 0:
        out.append("No independent news coverage was retrievable at analysis time, so evidence coverage is limited; the assessment may change as reporting develops.")
    out.append(f"The ML content-pattern model scored {round((ml.get('fake_probability') or 0) * 100)}% misinformation-like phrasing; it informed the assessment but did not determine it. Final confidence in the overall verdict ({overall}) is {round(confidence * 100)}%.")
    return out


def trace(claims_count: int, prioritized: int, fact_checks: int, news_hits: int, primary: int, pairs: int, clusters: int) -> list:
    return [
        f"Extracted {claims_count} factual claims from the article",
        f"Prioritized {prioritized} high-impact claims",
        f"Found {fact_checks} fact-check result(s)",
        f"Retrieved {news_hits} candidate news source(s)",
        f"Located {primary} primary-source candidate(s)",
        f"Compared {pairs} claim/evidence pair(s) with NLI",
        f"Grouped sources into {clusters} independent cluster(s)",
        "Evaluated source quality and independence",
        "Ran ML content-pattern analysis",
        "Generated the verification report",
    ]
