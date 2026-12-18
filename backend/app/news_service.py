# Live news aggregation layer.
# Providers (GDELT primary, RSS fallback) → cache → normalize → dedupe →
# cluster stories → feed. Cache TTLs: latest 60s, search/category/region 180s.
# Stale cache is served with a visible indicator when all providers fail.
#
# Images: providers attach *ranked* image candidates, news_images validates them
# (real raster, real pixels, not a tracking pixel), and the winning URL is cached
# alongside the article in the same feed cache entry. A story cluster gets a single
# representative image so three write-ups of one event never show three
# unrelated pictures, and the trending rail reuses that image rather than asking
# the network for anything new.
import hashlib
import json
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional
from urllib.parse import urlparse

from . import news_images, news_provider
from .schemas import NewsArticle

logger = logging.getLogger("truthscan.news")

FRESH_TTL = 60          # seconds — latest / trending
EXTENDED_TTL = 180      # seconds — search / category / region
# Consecutive failure cooldowns. A 429 always waits at least a minute so the
# provider is never hammered; the ladder grows to 15 minutes if the block persists.
GDELT_BACKOFF = [15, 60, 300, 900]
GDELT_RATE_LIMIT_FLOOR = 60

# Image resolution budget per feed build. Provider-supplied images are validated
# first (cheap, usually cached); Open Graph scraping only runs for articles that
# would otherwise render the placeholder.
MAX_IMAGE_VALIDATIONS = 44
MAX_OG_SCRAPES = 24
IMAGE_WORKERS = 8
VISIBLE_CLUSTERS = 25

_CACHE: Dict[str, dict] = {}       # key → {ts, data}
_STALE: Dict[str, dict] = {}       # last successful data per key
_RATE = {"gdelt": {"failures": 0, "next_attempt": 0.0, "reason": None}}
_PROVIDER_STATUS = {"gdelt": "AVAILABLE", "rss": "AVAILABLE", "cache": "AVAILABLE"}
_LAST_SUCCESS = {"gdelt": None, "rss": None}
_LAST_ERROR = {"value": None}


def _resolve_images(articles: List[dict], priority: Optional[List[int]] = None) -> List[dict]:
    """Attach a validated image_url to each article, or None when none is reliable.

    `priority` lists article indexes in the order they should consume the network
    budget — the lead article of every visible cluster first, so no card is left
    with a placeholder while an off-screen article burns the budget.

    Never raises: a missing image must never break an article.
    """
    if not articles:
        return articles

    order = list(priority) if priority else []
    order += [i for i in range(len(articles)) if i not in set(order)]
    # Provider-supplied images first: they are already in hand and usually cached.
    order.sort(key=lambda i: (0 if articles[i].get("image_candidates") else 1,))

    budget = {"validate": MAX_IMAGE_VALIDATIONS, "scrape": MAX_OG_SCRAPES}
    resolved: Dict[int, Optional[str]] = {}
    lock = threading.Lock()

    def work(i: int):
        art = articles[i]
        candidates = list(art.get("image_candidates") or [])
        # Google News links are redirects with no metadata; prefer the publisher URL
        # recovered at parse time when one is available.
        url = art.get("canonical_url") or art.get("url")
        if url and "news.google.com" in url:
            real = news_images.decode_google_news_url(url)
            if real:
                url = art["canonical_url"] = real
        scrapable = bool(url) and "news.google.com" not in url

        with lock:
            if candidates:
                if budget["validate"] > 0:
                    budget["validate"] -= 1
                else:
                    resolved[i] = None
                    return
        found = news_images.resolve(candidates) if candidates else None
        if found or not scrapable:
            resolved[i] = found
            return

        # Last resort in the resolution order: read the article's own Open Graph /
        # Twitter card image. Cached, so this never repeats for the same URL.
        with lock:
            allow = budget["scrape"] > 0
            if allow:
                budget["scrape"] -= 1
        if not allow:
            resolved[i] = None
            return
        resolved[i] = news_images.resolve(news_images.page_candidates(url))

    with ThreadPoolExecutor(max_workers=IMAGE_WORKERS) as ex:
        list(ex.map(work, order))

    for i, art in enumerate(articles):
        art["image_url"] = resolved.get(i)
        art.pop("image_candidates", None)
    return articles


def _cluster_image(cluster: dict) -> Optional[str]:
    """One representative image for the whole story cluster.

    Prefers the newest article that actually has an image; identical events
    covered by several outlets therefore share a single picture.
    """
    for art in cluster["articles"]:
        if art.get("image_url"):
            return art["image_url"]
    return None


def _dedupe(articles: List[dict]) -> List[dict]:
    seen_urls = set()
    seen_titles = set()
    out = []
    for a in articles:
        url = a.get("url")
        tkey = re.sub(r"\W+", " ", a.get("title", "").lower())[:60]
        if url in seen_urls or tkey in seen_titles:
            continue
        seen_urls.add(url)
        seen_titles.add(tkey)
        out.append(a)
    return out


def _tokens(title: str) -> set:
    return {t for t in re.findall(r"[a-z0-9]+", title.lower()) if t not in {"the", "a", "an", "of", "in", "on", "at", "for", "to", "and", "or", "is", "as", "by", "with", "from", "after", "over", "new"} and len(t) > 2}


def _same_story(tokens: set, ref: set) -> bool:
    """Do two headlines describe the same event?

    Pure Jaccard misses the common editorial case where two outlets write the same
    story with different framing ("Coast Guard finds debris from medical plane" vs
    "Searchers find debris of Boston-bound medical plane"). A shared set of
    distinctive words plus a looser overlap ratio catches those without collapsing
    unrelated coverage.
    """
    if not tokens or not ref:
        return False
    shared = tokens & ref
    union = tokens | ref
    jaccard = len(shared) / max(len(union), 1)
    if jaccard >= 0.40:
        return True
    return len(shared) >= 3 and jaccard >= 0.20


def cluster_stories(articles: List[dict]) -> List[dict]:
    clusters: List[dict] = []
    for art in articles:
        tokens = _tokens(art["title"])
        placed = False
        for c in clusters:
            if _same_story(tokens, _tokens(c["canonical_title"])):
                c["articles"].append(art)
                c["source_domains"].add(art["source_domain"])
                c["last_updated"] = max(c["last_updated"], art["published_at"])
                c["first_seen"] = min(c["first_seen"], art["published_at"])
                placed = True
                break
        if not placed:
            clusters.append({
                "story_id": hashlib.sha1(" ".join(sorted(tokens))[:60].encode()).hexdigest()[:10],
                "canonical_title": art["title"],
                "articles": [art],
                "source_domains": {art["source_domain"]},
                "first_seen": art["published_at"],
                "last_updated": art["published_at"],
            })
    for c in clusters:
        c["source_count"] = len(c["articles"])
        c["independent_source_count"] = len(c["source_domains"])
        c["articles"].sort(key=lambda a: a["published_at"], reverse=True)
        age_h = max((time.time() - c["last_updated"]) / 3600, 0.01)
        c["coverage_velocity"] = round(c["source_count"] / age_h, 2)
        c["breaking"] = c["source_count"] >= 3 and (time.time() - c["last_updated"]) < 7200 and c["independent_source_count"] >= 2
        # One picture per event, not one per write-up.
        c["image_url"] = _cluster_image(c)
    clusters.sort(key=lambda c: c["last_updated"], reverse=True)
    return clusters


def trending(clusters: List[dict], n: int = 6) -> List[dict]:
    def score(c):
        age_h = max((time.time() - c["last_updated"]) / 3600, 0.05)
        return c["source_count"] * 2 + c["independent_source_count"] * 3 + (1 / age_h) * 4 + c["coverage_velocity"]
    return sorted(clusters, key=score, reverse=True)[:n]


def _cluster_conflicts(cluster: dict) -> bool:
    """Detect conflicting claims across the articles in a cluster."""
    titles = [a["title"] for a in cluster["articles"][:6]]
    try:
        from .pipeline import nli
        for i in range(len(titles)):
            for j in range(i + 1, len(titles)):
                if nli.compare(titles[i], titles[j])["label"] == "CONTRADICTS":
                    return True
    except Exception:
        pass
    suspicious = re.compile(r"\b(fake|hoax|debunked|false|misleading|scam|rumor|debunk|no evidence)\b", re.I)
    return any(suspicious.search(t) for t in titles)


def trending_misinformation(clusters: List[dict], n: int = 5) -> List[dict]:
    """Rank active, multi-source story clusters and label them with the
    existing TruthScan ML model. Trending ≠ false: status comes from the
    model's fake probability, never from activity alone."""
    try:
        from .pipeline import model as model_mod
        predict = model_mod.predict
    except Exception:
        predict = None

    items = []
    now = time.time()
    for c in clusters:
        article_ml = []
        for a in c["articles"][:8]:
            ml = None
            if predict is not None:
                try:
                    ml = predict(f"{a['title']}\n{a.get('description') or ''}")
                except Exception:
                    ml = None
            article_ml.append({
                "id": a["id"], "title": a["title"], "source_domain": a.get("source_domain"),
                "url": a["url"], "published_at": a["published_at"], "image_url": a.get("image_url"),
                "ml": ml,
            })
        scored = [m["ml"] for m in article_ml if m.get("ml")]
        if scored:
            avg_fake = sum(m["fake_probability"] for m in scored) / len(scored)
            avg_conf = sum(m["confidence"] for m in scored) / len(scored)
        else:
            avg_fake, avg_conf = None, None

        if avg_fake is None:
            status = "UNCLEAR"
        elif avg_fake >= 0.75:
            status = "FALSE"
        elif avg_fake >= 0.55:
            status = "MISLEADING"
        elif avg_fake >= 0.40:
            status = "UNCLEAR"
        else:
            status = "VERIFIED"

        conflicting = _cluster_conflicts(c)
        age_h = max((now - c["last_updated"]) / 3600, 0.01)
        reasons = [f"{c['source_count']} related article{'s' if c['source_count'] != 1 else ''} detected"]
        if c["independent_source_count"] >= 2:
            reasons.append("reported by multiple sources")
        if conflicting:
            reasons.append("conflicting information detected")
        if age_h <= 24 or c["coverage_velocity"] >= 1.0:
            reasons.append("high recent activity")

        activity = c["source_count"] * 2 + c["independent_source_count"] * 3 + (1 / age_h) * 4 + c["coverage_velocity"]
        suspicion = (avg_fake or 0) * 6
        if c["independent_source_count"] < 2 and avg_fake is not None and avg_fake < 0.55:
            # Single-source, low-suspicion stories are not misinformation candidates.
            continue
        items.append({
            "story_id": c["story_id"],
            "topic": c["canonical_title"],
            "article_count": c["source_count"],
            "source_count": c["independent_source_count"],
            "status": status,
            "confidence": round(avg_conf, 2) if avg_conf is not None else None,
            "fake_probability": round(avg_fake, 2) if avg_fake is not None else None,
            "conflicting": conflicting,
            "breaking": c.get("breaking", False),
            "reasons": reasons,
            "last_updated": c["last_updated"],
            "image_url": c.get("image_url"),
            "articles": article_ml,
            "_score": round(activity + suspicion, 3),
        })
    items.sort(key=lambda it: it["_score"], reverse=True)
    for it in items:
        del it["_score"]
    return items[:n]


def what_we_know(cluster: dict) -> dict:
    confirmed, developing, unverified = [], [], []
    for a in cluster["articles"]:
        age_min = (time.time() - a["published_at"]) / 60
        if cluster["independent_source_count"] >= 3:
            confirmed.append(a["title"])
        elif age_min < 120:
            developing.append(a["title"])
        else:
            unverified.append(a["title"])
    return {"confirmed": confirmed[:3], "developing": developing[:3], "unverified": unverified[:3]}


def _cached(key: str, ttl: int) -> Optional[dict]:
    hit = _CACHE.get(key)
    if hit and time.time() - hit["ts"] < ttl:
        _PROVIDER_STATUS["cache"] = "HIT"
        return hit["data"]
    return None


def _store(key: str, data: dict):
    _CACHE[key] = {"ts": time.time(), "data": data}
    _STALE[key] = data
    _PROVIDER_STATUS["cache"] = "MISS"


def get_feed(category: str = "All", region: str = "Global", q: Optional[str] = None, timespan: str = "1d") -> dict:
    region = news_provider.normalize_region(region)
    category = (category or "All").strip() or "All"
    q = (q or "").strip() or None
    # Region is part of the key: news_global, news_india, ... never share entries.
    key = f"news:{region}:{category}:{q or ''}"
    ttl = FRESH_TTL if (category == "All" and not q) else EXTENDED_TTL

    logger.info("[NEWS] Request started region=%s category=%s q=%r key=%s", region, category, q, key)

    cached = _cached(key, ttl)
    if cached is not None:
        logger.info("[NEWS] Cache HIT key=%s", key)
        return {**cached, "cache_used": True, "provider_status": dict(_PROVIDER_STATUS)}
    logger.info("[NEWS] Cache MISS key=%s ttl=%ss", key, ttl)

    cached_any = _STALE.get(key)

    # Try GDELT first (fresh attempt)
    articles, err = _gdelt_fetch_articles(category, region, q)
    if articles:
        return _store_feed(key, articles, category, region, q, provider="gdelt", note=None)

    # RSS fallback — region-aware, never global coverage for a regional request
    try:
        rss = news_provider.RSSProvider()
        if q:
            articles = rss.search(q, region)
        elif category != "All":
            articles = rss.fetch_category(category, region)
        else:
            articles = rss.fetch_region(region)
        if articles:
            _PROVIDER_STATUS["rss"] = "AVAILABLE"
            _LAST_SUCCESS["rss"] = time.time()
            logger.info("[NEWS] Fallback provider=RSS region=%s category=%s articles=%s", region, category, len(articles))
            return _store_feed(key, articles, category, region, q, provider="rss", note="Showing coverage collected from RSS fallback while the primary provider recovers.")
        _PROVIDER_STATUS["rss"] = "ERROR"
        _LAST_ERROR["value"] = f"RSS returned no articles for {region}/{category}"
    except Exception as e:
        _PROVIDER_STATUS["rss"] = "ERROR"
        _LAST_ERROR["value"] = f"RSS fallback failed: {e}"
        logger.error("RSS fallback failed: %s", e)

    # Stale fallback
    if cached_any:
        logger.info("[NEWS] STALE FALLBACK key=%s", key)
        return {**cached_any, "cache_used": True, "stale": True,
                "note": "Showing recently retrieved coverage. Live refresh temporarily limited.",
                "provider_status": dict(_PROVIDER_STATUS)}

    # All providers failed, no cache
    logger.warning("[NEWS] All providers failed key=%s gdelt=%r", key, err)
    return {
        "query": key,
        "region": region,
        "category": category,
        "updated_at": None,
        "available": False,
        "article_count": 0,
        "clusters": [],
        "trending": [],
        "note": None,
        "error": "Live news is temporarily unavailable.",
        "provider_status": dict(_PROVIDER_STATUS),
        "retry_after": int(max(_RATE["gdelt"]["next_attempt"] - time.time(), 0)),
    }


def _gdelt_fetch_articles(category: str, region: str, q: Optional[str]):
    now = time.time()
    if now < _RATE["gdelt"]["next_attempt"]:
        wait = int(_RATE["gdelt"]["next_attempt"] - now)
        _PROVIDER_STATUS["gdelt"] = "RATE_LIMITED" if _RATE["gdelt"]["reason"] == "rate_limited" else "COOLDOWN"
        logger.info("[NEWS] GDELT in cooldown (%ss remaining) — using fallback", wait)
        return [], f"cooldown {wait}s"
    try:
        provider = news_provider.GDELTProvider()
        if q:
            articles = provider.search(q, region)
        elif category != "All":
            articles = provider.fetch_category(category, region)
        else:
            articles = provider.fetch_region(region)
        _RATE["gdelt"]["failures"] = 0
        _RATE["gdelt"]["reason"] = None
        _PROVIDER_STATUS["gdelt"] = "AVAILABLE"
        _LAST_SUCCESS["gdelt"] = time.time()
        logger.info("[NEWS] Provider=GDELT region=%s category=%s q=%r articles=%s", region, category, q, len(articles))
        return articles, None
    except news_provider.GDELTRateLimited as e:
        failures = _RATE["gdelt"]["failures"]
        backoff = max(GDELT_BACKOFF[min(failures, len(GDELT_BACKOFF) - 1)], GDELT_RATE_LIMIT_FLOOR)
        if e.retry_after:
            backoff = max(backoff, e.retry_after)
        _RATE["gdelt"]["failures"] = failures + 1
        _RATE["gdelt"]["next_attempt"] = time.time() + backoff
        _RATE["gdelt"]["reason"] = "rate_limited"
        _PROVIDER_STATUS["gdelt"] = "RATE_LIMITED"
        _LAST_ERROR["value"] = "GDELT rate limited (HTTP 429)"
        logger.warning("[NEWS] GDELT 429: backing off %ss (attempt %s)", backoff, failures + 1)
        return [], "rate_limited"
    except Exception as e:
        failures = _RATE["gdelt"]["failures"]
        backoff = GDELT_BACKOFF[min(failures, len(GDELT_BACKOFF) - 1)]
        _RATE["gdelt"]["failures"] = failures + 1
        _RATE["gdelt"]["next_attempt"] = time.time() + backoff
        _RATE["gdelt"]["reason"] = "error"
        _PROVIDER_STATUS["gdelt"] = "ERROR"
        _LAST_ERROR["value"] = f"GDELT error: {e}"
        logger.warning("[NEWS] GDELT error: %s (backoff %ss)", e, backoff)
        return [], str(e)


def _shape(article: dict) -> dict:
    """Coerce a provider record into the published NewsArticle contract."""
    try:
        return NewsArticle(**article).model_dump()
    except Exception:
        return dict(article)


def _store_feed(key: str, articles: List[dict], category: str, region: str, q: Optional[str], provider: str, note: Optional[str]) -> dict:
    deduped = _dedupe(articles)
    for a in deduped:
        a.setdefault("image_url", None)

    # Cluster once up front purely to learn what the reader will actually see, so
    # the image budget is spent on visible lead articles instead of off-screen ones.
    try:
        provisional = cluster_stories([dict(a) for a in deduped])
        placement = {}
        for rank_i, c in enumerate(provisional[:VISIBLE_CLUSTERS]):
            for pos, a in enumerate(c["articles"]):
                placement.setdefault(a["url"], (rank_i, pos))
        priority = sorted(range(len(deduped)), key=lambda i: placement.get(deduped[i]["url"], (10**6, 10**6)))
        deduped = _resolve_images(deduped, priority)
    except Exception as e:
        # A broken image pipeline must never cost us the articles themselves.
        logger.error("image resolution failed: %s", e)
        for a in deduped:
            a.pop("image_candidates", None)
            a["image_url"] = None

    deduped = [_shape(a) for a in deduped]
    clusters = cluster_stories(deduped)
    data = {
        "query": key,
        "region": region,
        "category": category,
        "updated_at": time.time(),
        "updated_at_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "available": True,
        "article_count": len(deduped),
        "article_images": sum(1 for a in deduped if a.get("image_url")),
        "clusters": clusters[:VISIBLE_CLUSTERS],
        "trending": trending(clusters),
        "trending_misinformation": trending_misinformation(clusters),
        "note": note,
        "provider": provider,
    }
    _CACHE[key] = {"ts": time.time(), "data": data}
    _STALE[key] = data
    logger.info("[NEWS] Feed stored key=%s provider=%s raw=%s deduped=%s clusters=%s returning=%s images=%s",
                key, provider, len(articles), len(deduped), len(clusters), min(len(clusters), VISIBLE_CLUSTERS), data["article_images"])
    news_images.persist()
    return {**data, "cache_used": False, "provider_status": dict(_PROVIDER_STATUS)}


def get_story(story_id: str) -> Optional[dict]:
    for v in list(_CACHE.values()) + list(_STALE.values()):
        data = v.get("data") if isinstance(v, dict) and "ts" in v else v
        if isinstance(data, dict):
            if "clusters" in data:
                for c in data["clusters"]:
                    if c["story_id"] == story_id:
                        return {**c, "what_we_know": what_we_know(c)}
            elif data.get("story_id") == story_id:
                return {**data, "what_we_know": what_we_know(data)}
    return None


def health() -> dict:
    last = max((ts for ts in _LAST_SUCCESS.values() if ts), default=None)
    return {
        "primary_provider": _PROVIDER_STATUS.get("gdelt", "UNKNOWN").lower(),
        "fallback_provider": _PROVIDER_STATUS.get("rss", "UNKNOWN").lower(),
        "cache": _PROVIDER_STATUS.get("cache", "UNKNOWN").lower(),
        "last_successful_fetch": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(last)) if last else None,
        "last_error": _LAST_ERROR["value"],
        "gdelt_cooldown_s": int(max(_RATE["gdelt"]["next_attempt"] - time.time(), 0)),
        "cached_feeds": len(_CACHE),
        "image_stats": news_images.stats(),
    }
