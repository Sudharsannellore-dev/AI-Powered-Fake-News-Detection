# Evidence layer: Google Fact Check search, GDELT news search, cache,
# source credibility scoring, dedup/syndication grouping, timeline.
import hashlib
import json
import os
import re
import time
from typing import Dict, List, Optional
from urllib.parse import urlparse

import httpx

from .cleaning import preprocess


class SearchFailed(Exception):
    """Raised when the evidence search itself could not be completed."""
    pass


GOOGLE_FACTCHECK_API_KEY = os.getenv("GOOGLE_FACTCHECK_API_KEY", "")
CACHE_TTL_S = int(os.getenv("TRUTHSCAN_CACHE_TTL_S", "3600"))
_CACHE: Dict[str, dict] = {}

# Documented initial engineering weights — NOT objective truth.
SOURCE_WEIGHTS = {
    "official_government": 0.95,
    "government_dept": 0.93,
    "official_institution": 0.92,
    "court_document": 0.92,
    "research_paper": 0.90,
    "fact_checker": 0.90,
    "major_publisher": 0.85,
    "secondary_news": 0.55,
    "blog": 0.45,
    "social_media": 0.20,
    "unknown": 0.45,
}

FACT_CHECKERS = {"pibfactcheck", "altnews", "boomlive", "factchecker.in", "snopes", "politifact", "africacheck", "factly", "apnews.com/fact-check", "fullfact"}
MAJOR_PUBLISHERS = {"reuters.com", "apnews.com", "thehindu.com", "bbc.com", "bbc.co.uk", "nytimes.com", "theguardian.com", "bloomberg.com", "indianexpress.com", "ndtv.com", "timesofindia.indiatimes.com", "hindustantimes.com", "aljazeera.com", "npr.org"}
SOCIAL = {"twitter.com", "x.com", "facebook.com", "instagram.com", "youtube.com", "reddit.com", "tiktok.com"}
GOVT_TLDS = (".gov.in", ".gov", ".nic.in", "gov.in")


def _domain(url: str) -> str:
    try:
        return urlparse(url).netloc.lower().replace("www.", "")
    except Exception:
        return ""


def source_type(url: str) -> str:
    d = _domain(url)
    if any(d.endswith(t) or t in d for t in GOVT_TLDS) or "pib" in d:
        return "official_government" if "pib" in d or "fact" in d else "government_dept"
    if d.endswith(".edu") or d.endswith(".ac.in"):
        return "research_paper"
    if any(fc in d for fc in FACT_CHECKERS) or "factcheck" in d:
        return "fact_checker"
    if d in MAJOR_PUBLISHERS:
        return "major_publisher"
    if d in SOCIAL or any(s in d for s in SOCIAL):
        return "social_media"
    if "medium.com" in d or "blogspot" in d or "wordpress" in d:
        return "blog"
    if d:
        return "secondary_news"
    return "unknown"


def credibility(url: str) -> float:
    return SOURCE_WEIGHTS.get(source_type(url), SOURCE_WEIGHTS["unknown"])


def _cache_key(ns: str, query: str) -> str:
    return hashlib.sha1(f"{ns}:{query.strip().lower()}".encode()).hexdigest()


def _cached(ns: str, query: str) -> Optional[list]:
    hit = _CACHE.get(_cache_key(ns, query))
    if hit and time.time() - hit["ts"] < CACHE_TTL_S:
        return hit["data"]
    return None


def _store(ns: str, query: str, data: list):
    _CACHE[_cache_key(ns, query)] = {"ts": time.time(), "data": data}


def google_factcheck_search(query: str) -> List[dict]:
    cached = _cached("fc", query)
    if cached is not None:
        return cached
    if not GOOGLE_FACTCHECK_API_KEY:
        return []
    try:
        r = httpx.get(
            "https://factchecktools.googleapis.com/v1alpha1/claims:search",
            params={"query": query[:200], "key": GOOGLE_FACTCHECK_API_KEY, "pageSize": 5, "languageCode": "en"},
            timeout=10,
        )
        data = r.json().get("claims", [])
        out = []
        for c in data:
            for rev in c.get("claimReview", [])[:1]:
                out.append({
                    "claimReviewed": c.get("text"),
                    "publisher": (rev.get("publisher") or {}).get("name"),
                    "url": rev.get("url"),
                    "rating": rev.get("textualRating"),
                    "title": rev.get("title"),
                    "reviewDate": rev.get("reviewDate"),
                    "claimDate": c.get("claimDate"),
                })
        _store("fc", query, out)
        return out
    except Exception as exc:
        # A failed fact-check API call must never be silently converted into
        # "no fact-checks found" (which would look like no evidence).
        raise SearchFailed(f"Google Fact Check search failed: {exc}") from exc


def build_queries(claim_text: str) -> List[str]:
    tokens = [t for t in preprocess(claim_text).split() if len(t) > 2][:10]
    if not tokens:
        return []
    base = " ".join(tokens[:6])
    return [base, f"{base} official statement", f'"{base}" fact check']


def gdelt_search(query: str, max_records: int = 8) -> List[dict]:
    cached = _cached("gdelt", query)
    if cached is not None:
        return cached
    # RSS (Google News) first: reliable and relevance-ranked for factual queries.
    out: List[dict] = []
    rss_ok = True
    try:
        from .. import news_provider
        articles = news_provider.RSSProvider().search(query, "Global", limit=max_records)
        out = [{
            "title": a.get("title"),
            "url": a.get("url"),
            "domain": a.get("source_domain"),
            "published": a.get("published_at"),
            "sourceCountry": a.get("region"),
        } for a in articles if a.get("url")]
    except Exception:
        rss_ok = False

    gdelt_out: List[dict] = []
    gdelt_hard_fail = False
    try:
        r = httpx.get(
            "https://api.gdeltproject.org/api/v2/doc/doc",
            params={"query": query, "mode": "artlist", "maxrecords": max_records, "format": "json", "sort": "datedesc"},
            timeout=12,
        )
        if r.status_code == 200:
            more = [{
                "title": a.get("title"),
                "url": a.get("url"),
                "domain": a.get("domain"),
                "published": a.get("seendate"),
                "sourceCountry": a.get("sourcecountry"),
            } for a in r.json().get("articles", []) if a.get("url")]
            seen = {o["url"] for o in out}
            gdelt_out = [m for m in more if m["url"] not in seen]
        elif r.status_code in (429, 403, 500, 502, 503):
            gdelt_hard_fail = True
    except Exception:
        gdelt_hard_fail = True

    out.extend(gdelt_out)

    # Both channels failing (or GDELT hard-failing with no RSS results) means
    # the search itself failed — that must not be reported as "no evidence".
    if not out and (gdelt_hard_fail or not rss_ok):
        raise SearchFailed("Evidence search failed (news providers unreachable or rate-limited).")

    # Failures are never cached — the next analysis retries instead of
    # remembering "no evidence" for an hour.
    if out:
        _store("gdelt", query, out)
    return out


def _norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", (t or "").lower())[:80]


def group_syndicated(results: List[dict]) -> List[dict]:
    """Collapse results that share a near-identical title into one cluster."""
    clusters: Dict[str, dict] = {}
    for r in results:
        key = _norm_title(r.get("title", ""))[:40] or _domain(r.get("url", ""))
        if key in clusters:
            clusters[key]["duplicates"].append(r)
        else:
            clusters[key] = {**r, "duplicates": []}
    return list(clusters.values())


def evidence_summary(results: List[dict]) -> dict:
    grouped = group_syndicated(results)
    domains = {_domain(r.get("url", "")) for r in grouped}
    return {
        "total_results": len(results),
        "independent_clusters": len(grouped),
        "unique_domains": len(domains),
        "max_credibility": round(max((credibility(r.get("url", "")) for r in grouped), default=0.0), 2),
    }
