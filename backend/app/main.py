import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import news_service, store
from .pipeline import article_service, claims as claims_mod, engine, evidence, extraction, model, nli, report_service
from .pipeline.evidence import SearchFailed
from .pipeline.cleaning import preprocess
from .pipeline import explain
from .schemas import TextRequest

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("truthscan")

app = FastAPI(title="TruthScan API", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)
PIPELINE_STEPS = [
    "Extracting claims",
    "Searching existing fact checks",
    "Searching news coverage",
    "Finding primary sources",
    "Comparing evidence",
    "Checking contradictions",
    "Evaluating source quality",
    "Running ML content analysis",
    "Generating verification report",
]


def _run_pipeline(extracted: dict) -> dict:
    steps = []
    text = extracted["text"]
    word_count = extracted.get("word_count") or len(text.split())
    profile = article_service.profile(text, extracted.get("title"), extracted.get("source"))

    claims = claims_mod.extract_claims(text, extracted.get("title"), max_claims=10 if word_count > 700 else 6 if word_count > 250 else 4)
    logger.info("Claims extracted: %d", len(claims))
    steps.append(PIPELINE_STEPS[0])

    fact_checks_all = []
    all_sources = []
    claims_results = []
    news_hits = 0
    search_failures = 0
    for claim in claims:
        base = " ".join(t for t in preprocess(claim["claim_text"]).split()[:8])
        strategies = {
            "exact": base,
            "official": f"{base} site:gov.in",
            "factcheck": f"{base} fact check",
            "news": base,
            "contradiction": f"{base} denied OR fake OR false",
        }
        results = []
        fc = []
        claim_search_failed = False
        try:
            fc = evidence.google_factcheck_search(strategies["factcheck"])
        except SearchFailed as exc:
            logger.warning("Fact-check search failed for claim '%s': %s", claim["claim_text"][:60], exc)
            claim_search_failed = True
        for q in (strategies["exact"], strategies["official"], strategies["contradiction"]):
            try:
                results.extend(evidence.gdelt_search(q))
            except SearchFailed as exc:
                logger.warning("News search failed for query '%s': %s", q[:60], exc)
                claim_search_failed = True
        news_hits += len(results)
        if claim_search_failed:
            search_failures += 1
        comparisons = []
        for r in evidence.group_syndicated(results)[:6]:
            ev_text = f"{r.get('title', '')} {r.get('domain', '')}"
            match = nli.compare(claim["claim_text"], ev_text)
            comparisons.append({
                "source": r.get("domain"),
                "title": r.get("title"),
                "url": r.get("url"),
                "published": r.get("published"),
                "credibility": evidence.credibility(r.get("url", "")),
                "source_type": evidence.source_type(r.get("url", "")),
                "match": match["label"],
                "entailment": match["entailment"],
                "contradiction": match["contradiction"],
                "neutral": match["neutral"],
                "method": match["method"],
            })
        verdict, confidence = engine._claim_verdict(fc, comparisons)
        logger.info(
            "Claim '%s': %d support, %d contradict, %d mention -> %s (%.2f)",
            claim["claim_text"][:50],
            sum(1 for c in comparisons if c["match"] == "SUPPORTS"),
            sum(1 for c in comparisons if c["match"] == "CONTRADICTS"),
            sum(1 for c in comparisons if c["match"] == "MENTIONS"),
            verdict, confidence,
        )
        claims_results.append({
            "claim": claim["claim_text"],
            "claim_type": claim.get("claim_type"),
            "importance": claim["importance"],
            "verdict": verdict,
            "confidence": confidence,
            "evidence": comparisons,
        })
        fact_checks_all.extend(fc)
        all_sources.extend(comparisons)

    # A total evidence-search outage is an operational failure, not "the
    # article could not be verified" — report it as such (503), never as UNVERIFIED.
    if search_failures and search_failures == len(claims) and not all_sources:
        logger.error("All evidence searches failed; aborting analysis as a service error.")
        raise HTTPException(status_code=503, detail="Evidence search failed. Unable to retrieve sources right now; please try again.")
    steps.extend([PIPELINE_STEPS[1], PIPELINE_STEPS[2], PIPELINE_STEPS[3]])

    # 5. evidence comparison already done per claim
    steps.extend([PIPELINE_STEPS[4], PIPELINE_STEPS[5], PIPELINE_STEPS[6]])

    # 6. ML content-pattern score
    try:
        ml = model.predict(text)
        ml["score_name"] = "content_pattern_score"
    except model.ModelUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    steps.append(PIPELINE_STEPS[7])

    # 7. final assessment
    primary = [s for s in all_sources if s["source_type"] in ("official_government", "government_dept", "research_paper", "court_document")]
    assessment = engine.final_assessment(claims_results, ml, evidence_fresh=True, fact_checks=fact_checks_all)
    steps.append(PIPELINE_STEPS[8])
    supporting = sum(1 for s in all_sources if s["match"] == "SUPPORTS")
    contradicting = sum(1 for s in all_sources if s["match"] == "CONTRADICTS")
    logger.info("Sources found: %d", len(all_sources))
    logger.info("Supporting sources: %d", supporting)
    logger.info("Contradicting sources: %d", contradicting)
    logger.info("Final verdict: %s", assessment["overall_verdict"])
    logger.info("Confidence: %s", assessment["confidence"])

    source_quality = {
        "total_sources": len(all_sources),
        "independent": len({s["source"] for s in all_sources}),
        "avg_credibility": round(sum(s["credibility"] for s in all_sources) / max(len(all_sources), 1), 2),
        "note": "Credibility weights are the project's documented engineering weights, not objective truth.",
    }
    coverage = "FULL" if (fact_checks_all or all_sources) else "NONE"
    reasoning = report_service.reasoning(claims_results, fact_checks_all, source_quality, ml, assessment["overall_verdict"])
    numeric = report_service.find_numeric_conflicts(claims_results)
    paragraphs = report_service.paragraphs(claims_results, fact_checks_all, source_quality, ml, assessment["overall_verdict"], assessment["confidence"])
    pairs = sum(len(c.get("evidence", [])) for c in claims_results)
    clusters = len({s["source"] for s in all_sources})
    trace = report_service.trace(len(claims), len(claims_results), len(fact_checks_all), news_hits, len(primary), pairs, clusters)

    related = []
    seen = set()
    for s in all_sources:
        if s.get("url") and s["url"] not in seen:
            seen.add(s["url"])
            related.append({"title": s.get("title"), "source": s.get("source"), "url": s.get("url"), "published": s.get("published"), "match": s.get("match")})
    related = related[:10]

    verdicts = [c["verdict"] for c in claims_results]
    analysis_summary = {
        "claims_checked": len(claims_results),
        "verified": sum(1 for v in verdicts if v == "SUPPORTED"),
        "partially_true": sum(1 for v in verdicts if v == "PARTIALLY SUPPORTED"),
        "contradicted": sum(1 for v in verdicts if v == "CONTRADICTED"),
        "unverified": sum(1 for v in verdicts if v == "UNVERIFIED"),
        "mixed": sum(1 for v in verdicts if v == "MIXED"),
        "sources_analyzed": len(all_sources),
        "fact_checks": len(fact_checks_all),
        "primary_sources": len(primary),
    }

    result = {
        **assessment,
        "executive_summary": report_service.executive_summary(claims_results, assessment["overall_verdict"]),
        "reasoning": reasoning,
        "numeric_conflicts": numeric,
        "fake_probability": ml.get("fake_probability"),
        "real_probability": ml.get("real_probability"),
        "claims": claims_results,
        "fact_checks": fact_checks_all[:10],
        "supporting_sources": [s for s in all_sources if s["match"] == "SUPPORTS"],
        "contradicting_sources": [s for s in all_sources if s["match"] == "CONTRADICTS"],
        "primary_sources": primary,
        "primary_source_found": len(primary) > 0,
        "ml_analysis": ml,
        "source_quality": source_quality,
        "article_profile": profile,
        "article_metadata": {
            "source": extracted.get("source"),
            "title": extracted.get("title"),
            "word_count": word_count,
            "language": profile.get("language"),
        },
        "evidence_coverage": coverage,
        "reasoning_paragraphs": paragraphs,
        "analysis_summary": analysis_summary,
        "related_news": related,
        "trace": trace,
        "steps": steps,
        "explainability": explain.build(extracted, claims_results, fact_checks_all, primary, ml, source_quality, assessment),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    return store.save(result, result["article_metadata"])


@app.post("/api/analyze")
def analyze(payload: TextRequest):
    try:
        extracted = extraction.extract_from_text(payload.text)
    except extraction.ExtractionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _run_pipeline(extracted)


class UrlReq(BaseModel):
    url: str = Field(..., min_length=1)


@app.post("/api/analyze/url")
def analyze_url(payload: UrlReq):
    try:
        extracted = extraction.extract_from_url(payload.url)
    except extraction.ExtractionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return _run_pipeline(extracted)


@app.post("/api/analyze/text")
def analyze_text(payload: TextRequest):
    return analyze(payload)


@app.post("/api/analyze/file")
async def analyze_file(file: UploadFile = File(...)):
    data = await file.read()
    try:
        extracted = extraction.extract_from_file(file.filename or "upload", data)
    except extraction.ExtractionError as exc:
        msg = str(exc)
        code = 413 if "limit" in msg else 415 if "Unsupported" in msg else 400
        raise HTTPException(status_code=code, detail=msg)
    return _run_pipeline(extracted)


@app.post("/api/claims/extract")
def extract_claims_endpoint(payload: TextRequest):
    return claims_mod.extract_claims(payload.text)


@app.post("/api/factcheck/search")
def factcheck_endpoint(payload: TextRequest):
    try:
        return evidence.google_factcheck_search(payload.text)
    except SearchFailed as exc:
        raise HTTPException(status_code=503, detail=str(exc))


class CompareReq(BaseModel):
    claim: str
    evidence: str


@app.post("/api/evidence/compare")
def compare_endpoint(payload: CompareReq):
    return nli.compare(payload.claim, payload.evidence)


@app.post("/api/evidence/search")
def evidence_search_endpoint(payload: TextRequest):
    try:
        return evidence.gdelt_search(payload.text)
    except SearchFailed as exc:
        raise HTTPException(status_code=503, detail=str(exc))


def _find_article(article_id: str):
    for v in news_service._CACHE.values():
        data = v.get("data")
        if isinstance(data, dict) and "clusters" in data:
            for c in data["clusters"]:
                for a in c["articles"]:
                    if a["id"] == article_id:
                        return a
        if isinstance(data, list):
            for a in data:
                if isinstance(a, dict) and a.get("id") == article_id:
                    return a
    return None


@app.get("/api/news/latest")
def news_latest(category: str = "All", region: str = "Global", q: Optional[str] = None):
    try:
        return news_service.get_feed(category, region, q)
    except Exception as exc:
        logger.exception("news fetch failed")
        raise HTTPException(status_code=503, detail="Live news is temporarily unavailable.")


@app.get("/api/news/health")
def news_health():
    return news_service.health()


@app.get("/api/news/trending")
def news_trending(category: str = "All", region: str = "Global"):
    return news_service.get_feed(category, region).get("trending", [])


@app.get("/api/news/category/{name}")
def news_category(name: str, region: str = "Global"):
    return news_service.get_feed(name, region)


@app.get("/api/news/regions/{name}")
def news_region(name: str, category: str = "All"):
    return news_service.get_feed(category, name)


@app.get("/api/news/search")
def news_search(q: str = "", region: str = "Global"):
    if not q.strip():
        raise HTTPException(status_code=400, detail="Query required")
    return news_service.get_feed("All", region, q)


@app.get("/api/news/story/{story_id}")
def news_story(story_id: str):
    story = news_service.get_story(story_id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found")
    return story


@app.post("/api/news/{article_id}/verify")
def news_verify(article_id: str):
    article = _find_article(article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    text = f"{article['title']}\n{article.get('description') or ''}"
    extracted = extraction.extract_from_text(text)
    extracted["source"] = article.get("source_domain")
    extracted["title"] = article.get("title")
    return _run_pipeline(extracted)


@app.get("/api/history")
def history():
    return [
        {
            "id": i["id"],
            "title": i.get("article_metadata", {}).get("title"),
            "source": i.get("article_metadata", {}).get("source"),
            "prediction": i.get("overall_verdict", i.get("prediction")),
            "confidence": i.get("confidence"),
            "model": i.get("ml_analysis", {}).get("model", i.get("model")),
            "created_at": i["created_at"],
        }
        for i in store.list_all()
    ]


@app.get("/api/analysis/{analysis_id}")
def analysis(analysis_id: str):
    item = store.get(analysis_id)
    if not item:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    return item
