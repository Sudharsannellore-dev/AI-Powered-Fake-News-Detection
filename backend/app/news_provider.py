# Provider abstraction for live news.
# Each provider converts external data into the shared NewsArticle dict:
# {id, title, description, url, source, source_domain, published_at, image_url,
#  category, region, language, provider, retrieved_at}
#
# Providers also register *ranked* image candidates (see news_images) instead of
# trusting a single URL. Resolution and validation happen once, centrally, in
# news_service, so a provider can never smuggle an unverified image into the feed.
import hashlib
import logging
import re
import time
from datetime import datetime
from typing import Dict, List, Optional
from urllib.parse import quote, urlparse
from xml.etree import ElementTree as ET

import httpx

from . import news_images

logger = logging.getLogger("truthscan.news")

# Free, key-less feeds. Only feeds that actually respond are usable at runtime.
TOP_FEEDS = {
    "Global": "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en",
    "India": "https://news.google.com/rss?hl=en-IN&gl=IN&ceid=IN:en",
    "USA": "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en",
    "Europe": "https://news.google.com/rss?hl=en-GB&gl=GB&ceid=GB:en",
    "Asia": "https://news.google.com/rss?hl=en-SG&gl=SG&ceid=SG:en",
    "Middle East": "https://news.google.com/rss?hl=en&gl=AE&ceid=AE:en",
    "Africa": "https://news.google.com/rss?hl=en&gl=ZA&ceid=ZA:en",
}

# Region → Google News edition (hl, gl, ceid) used for region-scoped RSS searches.
REGION_EDITIONS = {
    "Global": ("en-US", "US", "US:en"),
    "India": ("en-IN", "IN", "IN:en"),
    "USA": ("en-US", "US", "US:en"),
    "Europe": ("en-GB", "GB", "GB:en"),
    "Asia": ("en-SG", "SG", "SG:en"),
    "Middle East": ("en", "AE", "AE:en"),
    "Africa": ("en", "ZA", "ZA:en"),
}

# Region → GDELT DOC 2.0 `sourcecountry:` FIPS codes. Global stays unfiltered so
# the primary provider is asked for regional outlets, not global coverage that is
# filtered again in the client.
REGION_SOURCE_COUNTRIES = {
    "India": ["IN"],
    "USA": ["US"],
    "Europe": ["UK", "GM", "FR", "IT", "SP", "NL", "BE", "EI", "SW", "NO", "DA", "FI", "PO", "AU", "SZ", "PL", "EZ", "GR", "RO", "HU"],
    "Asia": ["CH", "JA", "KS", "SN", "MY", "TH", "RP", "ID", "VM", "TW", "HK", "BG", "PK", "CE", "NP"],
    "Middle East": ["AE", "SA", "QA", "KU", "BA", "MU", "JO", "LE", "IS", "TU", "EG", "IZ", "IR"],
    "Africa": ["SF", "NI", "KE", "GH", "ET", "TZ", "UG", "SG", "MO", "TS", "AG", "CM", "BC"],
}

_REGION_ALIASES = {
    "global": "Global", "world": "Global", "all": "Global",
    "india": "India", "in": "India",
    "usa": "USA", "us": "USA", "united states": "USA", "america": "USA",
    "europe": "Europe", "eu": "Europe",
    "asia": "Asia",
    "middle east": "Middle East", "middleeast": "Middle East", "middle-east": "Middle East", "mena": "Middle East",
    "africa": "Africa",
}


def normalize_region(region: Optional[str]) -> str:
    if not region or not region.strip():
        return "Global"
    key = re.sub(r"\s+", " ", region.strip().lower())
    if key in _REGION_ALIASES:
        return _REGION_ALIASES[key]
    return region.strip().title()


def region_source_filter(region: str) -> str:
    codes = REGION_SOURCE_COUNTRIES.get(region)
    if not codes:
        return ""
    if len(codes) == 1:
        return f"sourcecountry:{codes[0]}"
    return "sourcecountry:(" + " OR ".join(codes) + ")"


def _join_query(*parts: str) -> str:
    return " ".join(p.strip() for p in parts if p and p.strip())


class ProviderError(Exception):
    """Base error for external news providers."""


class GDELTRateLimited(ProviderError):
    def __init__(self, retry_after: Optional[str] = None):
        self.retry_after = int(retry_after) if retry_after and str(retry_after).isdigit() else None
        super().__init__("GDELT rate limited (HTTP 429)")

# Outlets that reliably publish real photography alongside their RSS output.
# Google News' aggregate feed is deliberately NOT in this list: its items almost
# never carry media, so leading with it would starve the feed of real imagery.
PHOTO_FEEDS = [
    ("BBC", "https://feeds.bbci.co.uk/news/rss.xml"),
    ("The Guardian", "https://www.theguardian.com/world/rss"),
    ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml"),
    ("NPR", "https://feeds.npr.org/1001/rss.xml"),
    ("CNN", "http://rss.cnn.com/rss/edition.rss"),
]

FEED_ARTICLE_LIMIT = 45      # per outlet — leaves headroom after dedupe/clustering
FEED_WITH_IMAGES = 24        # keep at most this many per outlet, images first

# Outlet category RSS feeds: they carry the outlet's own media (media:content /
# enclosures), unlike Google News search results, which never do. Fetching the
# publisher's category feed directly is what keeps `image_url` populated for every
# category tab instead of only for "All".
CATEGORY_FEEDS = {
    "sports": [
        ("BBC Sport", "https://feeds.bbci.co.uk/sport/rss.xml"),
        ("The Guardian Sport", "https://www.theguardian.com/sport/rss"),
        ("CNN Sports", "http://rss.cnn.com/rss/edition_sport.rss"),
        ("Sky Sports", "https://www.skysports.com/rss/11095"),
    ],
    "technology": [
        ("BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
        ("The Guardian Technology", "https://www.theguardian.com/technology/rss"),
    ],
    "health": [
        ("BBC Health", "https://feeds.bbci.co.uk/news/health/rss.xml"),
        ("The Guardian Health", "https://www.theguardian.com/lifeandstyle/health/rss"),
    ],
    "business": [
        ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
        ("The Guardian Business", "https://www.theguardian.com/uk/business/rss"),
        ("CNN Business", "http://rss.cnn.com/rss/money_news_international.rss"),
    ],
    "science": [
        ("BBC Science", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
        ("The Guardian Science", "https://www.theguardian.com/science/rss"),
    ],
    "entertainment": [
        ("BBC Entertainment", "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml"),
        ("The Guardian Entertainment", "https://www.theguardian.com/uk/culture/rss"),
        ("CNN Entertainment", "http://rss.cnn.com/rss/edition_entertainment.rss"),
    ],
    "world": [
        ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
        ("The Guardian World", "https://www.theguardian.com/world/rss"),
    ],
    "politics": [
        ("BBC Politics", "https://feeds.bbci.co.uk/news/politics/rss.xml"),
        ("The Guardian Politics", "https://www.theguardian.com/politics/rss"),
    ],
    "climate": [
        ("BBC Climate", "https://feeds.bbci.co.uk/news/science_and_environment/rss.xml"),
        ("The Guardian Climate", "https://www.theguardian.com/environment/climate-change-network/rss"),
    ],
    "crime": [
        ("BBC UK Crime", "https://feeds.bbci.co.uk/news/uk/rss.xml"),
        ("The Guardian UK", "https://www.theguardian.com/uk-news/rss"),
    ],
    "india": [
        ("BBC India", "https://feeds.bbci.co.uk/news/world/asia/india/rss.xml"),
        ("The Guardian India", "https://www.theguardian.com/world/india-news/rss"),
        ("The Hindu", "https://www.thehindu.com/news/national/feeder/default.rss"),
    ],
}

# GDELT's DOC 2.0 index only reliably answers over a multi-day window: a 1-day
# timespan returns an empty article list. 3 days sorted by DateDesc still yields
# the freshest coverage available.
GDELT_TIMESPAN = "3d"
GDELT_TIMEOUT = 20.0

# GDELT rejects a query made purely of operators (e.g. "sourcelang:english"
# returns nothing), so the "latest news" query is anchored on a broad set of
# high-frequency news terms.
LATEST_TERMS = (
    "government", "election", "economy", "war", "protest", "climate",
    "technology", "health", "sports", "court", "police", "company", "crisis",
)
LATEST_QUERY = "sourcelang:english (" + " OR ".join(LATEST_TERMS) + ")"



def _domain(url: str) -> str:
    try:
        return urlparse(url).netloc.lower().replace("www.", "")
    except Exception:
        return ""


def _normalize(title: str, url: str, source: str, published: Optional[float], provider: str) -> dict:
    return {
        "id": hashlib.sha1(url.encode()).hexdigest()[:12],
        "title": title,
        "description": "",
        "url": url,
        "source": source,
        "source_domain": _domain(url) or source,
        "published_at": published or time.time(),
        "image_url": None,
        "category": None,
        "region": None,
        "language": "en",
        "provider": provider,
        "retrieved_at": time.time(),
    }


_TAG_RE = re.compile(r"<[^>]+>")


def _clean_text(raw: Optional[str], limit: int = 320) -> str:
    if not raw:
        return ""
    text = _TAG_RE.sub(" ", raw)
    for entity, char in (("&amp;", "&"), ("&quot;", '"'), ("&#39;", "'"), ("&nbsp;", " "), ("&lt;", "<"), ("&gt;", ">")):
        text = text.replace(entity, char)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        cut = text[:limit].rsplit(" ", 1)[0]
        text = (cut or text[:limit]).rstrip(" ,;:.-") + "…"
    return text


def _parse_rss(xml_text: str, provider: str, source_name: str = None) -> List[dict]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        logger.error("RSS parse error (%s): %s", source_name or provider, e)
        return []
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not title or not link:
            continue
        pub = None
        pubtext = item.findtext("pubDate")
        if pubtext:
            try:
                from email.utils import parsedate_to_datetime
                pub = parsedate_to_datetime(pubtext).timestamp()
            except Exception:
                pub = None
        # Google News puts the outlet in <source>
        source = item.findtext("source") or source_name or urlparse(link).netloc
        art = _normalize(title, link, source, pub, provider)
        if art["source_domain"] == "news.google.com" and source:
            art["source_domain"] = source
        raw_desc = item.findtext("description") or item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded")
        art["description"] = _clean_text(raw_desc)
        # Google News wraps every headline in a redirect link. Recovering the real
        # article URL lets us look up its Open Graph image, which the aggregate feed
        # never carries.
        art["canonical_url"] = _canonical_url(link, raw_desc)
        # Google News appends " - Outlet Name" to every headline; strip it so the
        # card headline reads like the outlet wrote it.
        if art["source_domain"] and art["source_domain"] in title:
            stripped = re.sub(r"\s*[-–—|]\s*" + re.escape(art["source_domain"]) + r"\s*$", "", title).strip()
            if len(stripped) > 20:
                title = art["title"] = stripped
        art["image_candidates"] = _rss_candidates(item, link)
        out.append(art)
    return out


def _canonical_url(link: str, description: Optional[str]) -> str:
    """For Google News redirects, dig the publisher's real URL out of the summary."""
    if "news.google.com" not in (link or ""):
        return link
    for m in re.finditer(r'href=["\'](https?://[^"\']+)["\']', description or ""):
        candidate = m.group(1)
        if "news.google.com" not in candidate and "google.com" not in urlparse(candidate).netloc:
            return candidate
    return link


def _rss_candidates(item, base_url: str) -> List[dict]:
    """Ranked image candidates carried by an RSS item.

    media:thumbnail and media:content are the publisher's own featured/social
    image, so they outrank an <img> scraped out of the summary HTML.
    """
    raw: List[dict] = []
    for tag in item.iter():
        local = tag.tag.split("}")[-1].lower()
        if local == "thumbnail":
            url = news_images.absolutize(tag.get("url"), base_url)
            if url:
                raw.append({"url": url, "tier": news_images.TIER_SOCIAL})
        elif local == "content":
            url = news_images.absolutize(tag.get("url"), base_url)
            medium = (tag.get("medium") or "").lower()
            if url and (tag.get("type", "").startswith("image") or medium == "image"):
                raw.append({"url": url, "tier": news_images.TIER_SOCIAL})
        elif local == "enclosure":
            url = news_images.absolutize(tag.get("url"), base_url)
            if url and (tag.get("type", "").startswith("image") or news_images.looks_like_image_url(url)):
                raw.append({"url": url, "tier": news_images.TIER_RSS})
    for m in re.finditer(r'<img[^>]+src=["\']([^"\']+)["\']', item.findtext("description") or ""):
        url = news_images.absolutize(m.group(1), base_url)
        if url:
            raw.append({"url": url, "tier": news_images.TIER_INLINE})
    return news_images.finalise_candidates(raw, base_url)


def _gdelt_articles(data: dict) -> List[dict]:
    out = []
    for a in data.get("articles", []):
        if not a.get("url") or not a.get("title"):
            continue
        ts = None
        try:
            ts = datetime.strptime(a.get("seendate", ""), "%Y%m%dT%H%M%SZ").timestamp()
        except Exception:
            ts = time.time()
        art = _normalize(a["title"], a["url"], a.get("domain"), ts, "gdelt")
        art["region"] = a.get("sourcecountry")
        art["language"] = a.get("language")
        # GDELT's DOC 2.0 `socialimage` is the article's real social-sharing image.
        art["image_candidates"] = news_images.finalise_candidates(
            [{"url": a.get("socialimage"), "tier": news_images.TIER_GDELT}], a["url"]
        )
        out.append(art)
    return out


class Provider:
    name = "base"

    def fetch_latest(self, region: str = "Global", limit: int = 30) -> List[dict]:
        raise NotImplementedError

    def search(self, q: str, region: str = "Global", limit: int = 30) -> List[dict]:
        raise NotImplementedError

    def fetch_category(self, category: str, region: str = "Global", limit: int = 30) -> List[dict]:
        raise NotImplementedError

    def fetch_region(self, region: str, limit: int = 30) -> List[dict]:
        raise NotImplementedError


class GDELTProvider(Provider):
    """GDELT DOC 2.0 primary provider.

    `mode=artlist` is the only GDELT mode that returns machine-readable JSON, and
    every record it returns carries `socialimage` — the article's real
    social-sharing image. (The `artgallery` / `imagecollageshare` modes also expose
    images but are HTML-only and cost a second request against an endpoint that
    rate-limits to roughly one call every five seconds, so we take the images from
    the single call we already make.)

    To honour "prefer articles that contain a real social-sharing image" without
    extra requests, we over-fetch and then promote the imaged records, keeping
    recency order within each group.
    """

    name = "gdelt"
    ENDPOINT = "https://api.gdeltproject.org/api/v2/doc/doc"
    OVERFETCH = 2

    def _run(self, query: str, timespan: str = GDELT_TIMESPAN, limit: int = 30) -> List[dict]:
        fetch = min(max(limit * self.OVERFETCH, limit), 250)
        params = {"query": query or "news", "mode": "artlist", "maxrecords": fetch,
                  "format": "json", "sort": "DateDesc", "timespan": timespan}
        logger.info("PROVIDER=GDELT query=%r timespan=%s maxrecords=%s", query, timespan, fetch)
        r = httpx.get(self.ENDPOINT, params=params, timeout=GDELT_TIMEOUT, follow_redirects=True)
        logger.info("PROVIDER=GDELT status=%s retry_after=%s", r.status_code, r.headers.get("retry-after"))
        if r.status_code == 429:
            raise GDELTRateLimited(r.headers.get("retry-after"))
        r.raise_for_status()
        try:
            articles = _gdelt_articles(r.json())
        except Exception as e:
            raise ValueError(f"GDELT malformed data: {e}")
        return self._prefer_imaged(articles, limit)

    @staticmethod
    def _prefer_imaged(articles: List[dict], limit: int) -> List[dict]:
        if len(articles) <= limit:
            return articles
        with_img = [a for a in articles if a.get("image_candidates")]
        without = [a for a in articles if not a.get("image_candidates")]
        kept = with_img[:limit]
        if len(kept) < limit:
            kept += without[: limit - len(kept)]
        logger.info("GDELT image-preference kept=%s (with social image=%s)", len(kept), len(with_img))
        return kept

    def fetch_latest(self, region: str = "Global", limit: int = 30) -> List[dict]:
        return self._run(_join_query(LATEST_QUERY, region_source_filter(region)), limit=limit)

    def search(self, q: str, region: str = "Global", limit: int = 30) -> List[dict]:
        base = f'"{q}"' if " " in q.strip() else q.strip()
        return self._run(_join_query(base, "sourcelang:english", region_source_filter(region)), limit=limit)

    def fetch_category(self, category: str, region: str = "Global", limit: int = 30) -> List[dict]:
        return self._run(_join_query(category, "sourcelang:english", region_source_filter(region)), limit=limit)

    def fetch_region(self, region: str, limit: int = 30) -> List[dict]:
        flt = region_source_filter(region)
        if flt:
            return self._run(_join_query(LATEST_QUERY, flt), limit=limit)
        if region and region != "Global":
            return self._run(region, limit=limit)
        return self._run(LATEST_QUERY, limit=limit)


class RSSProvider(Provider):
    name = "rss"
    PER_OUTLET = 8           # keeps the feed from collapsing onto a single outlet

    @staticmethod
    def _get(url: str, timeout: float = 12):
        return httpx.get(url, timeout=timeout, headers={"User-Agent": news_images.USER_AGENT}, follow_redirects=True)

    def _fetch_outlets(self, limit: int) -> List[dict]:
        """Outlet feeds first: they are the ones that publish real photography."""
        per_outlet: List[List[dict]] = []
        for name, url in PHOTO_FEEDS:
            try:
                r = self._get(url)
                if r.status_code >= 400:
                    logger.error("RSS outlet %s HTTP %s", name, r.status_code)
                    continue
                parsed = _parse_rss(r.text, "rss", source_name=name)[:FEED_ARTICLE_LIMIT]
                picked = self._prefer_imaged(parsed, min(self.PER_OUTLET, FEED_WITH_IMAGES))
                if picked:
                    per_outlet.append(picked)
            except Exception as e:
                logger.error("RSS outlet %s failed: %s", name, e)
        # Round-robin so BBC cannot fill the entire feed ahead of the other outlets.
        out: List[dict] = []
        for i in range(max((len(p) for p in per_outlet), default=0)):
            for bucket in per_outlet:
                if i < len(bucket):
                    out.append(bucket[i])
                if len(out) >= limit:
                    return out[:limit]
        return out[:limit]

    def _fetch_top(self, region: str, limit: int) -> List[dict]:
        url = TOP_FEEDS.get(region, TOP_FEEDS["Global"])
        try:
            r = self._get(url)
            if r.status_code >= 400:
                logger.error("RSS top feed %s HTTP %s", region, r.status_code)
                return []
            parsed = _parse_rss(r.text, "rss")[:limit]
            logger.info("RSS top feed region=%s articles=%s", region, len(parsed))
            return parsed
        except Exception as e:
            logger.error("RSS top feed %s failed: %s", region, e)
            return []

    def _fetch_search(self, q: str, region: str, limit: int) -> List[dict]:
        hl, gl, ceid = REGION_EDITIONS.get(region, REGION_EDITIONS["Global"])
        url = f"https://news.google.com/rss/search?q={quote(q)}&hl={hl}&gl={gl}&ceid={ceid}"
        logger.info("PROVIDER=RSS search region=%s q=%r", region, q)
        try:
            r = self._get(url)
            if r.status_code >= 400:
                logger.error("RSS search %s HTTP %s", region, r.status_code)
                return []
            parsed = _parse_rss(r.text, "rss")[:limit]
            logger.info("RSS search region=%s q=%r articles=%s", region, q, len(parsed))
            return parsed
        except Exception as e:
            logger.error("RSS search %s q=%r failed: %s", region, q, e)
            return []

    @staticmethod
    def _prefer_imaged(articles: List[dict], limit: int) -> List[dict]:
        if len(articles) <= limit:
            return articles
        with_img = [a for a in articles if a.get("image_candidates")]
        without = [a for a in articles if not a.get("image_candidates")]
        kept = with_img[:limit]
        if len(kept) < limit:
            kept += without[: limit - len(kept)]
        return kept

    def fetch_latest(self, region: str = "Global", limit: int = 30) -> List[dict]:
        if region != "Global":
            # Regional views must not be filled with global outlet coverage: lead
            # with the regional edition feed, then top up with a region-scoped search.
            out = self._fetch_top(region, limit)
            if len(out) < limit:
                seen = {a["url"] for a in out}
                for art in self._fetch_search(region, region, limit - len(out)):
                    if art["url"] not in seen:
                        seen.add(art["url"])
                        out.append(art)
            if not out:
                logger.warning("RSS regional feed empty for %s", region)
            return out[:limit]

        # Outlet feeds lead: Google News RSS rarely carries media, so putting it
        # first would push every real photograph out of the feed.
        out = self._fetch_outlets(limit)
        seen = {a["url"] for a in out}
        for art in self._fetch_top(region, limit):
            if art["url"] not in seen and len(out) < limit:
                seen.add(art["url"])
                out.append(art)
        return out[:limit]

    def search(self, q: str, region: str = "Global", limit: int = 30) -> List[dict]:
        return self._fetch_search(q, region, limit)

    def fetch_category(self, category: str, region: str = "Global", limit: int = 30) -> List[dict]:
        feeds = CATEGORY_FEEDS.get((category or "").strip().lower())
        if feeds:
            # Publisher category feeds first: their items carry real
            # media/enclosures that become a validated `image_url`. Fall back to a
            # Google News search only when every outlet feed failed.
            per_outlet: List[List[dict]] = []
            for name, url in feeds:
                try:
                    r = self._get(url)
                    if r.status_code >= 400:
                        logger.error("Category feed %s HTTP %s", name, r.status_code)
                        continue
                    parsed = _parse_rss(r.text, "rss", source_name=name)[:FEED_ARTICLE_LIMIT]
                    picked = self._prefer_imaged(parsed, min(self.PER_OUTLET, FEED_WITH_IMAGES))
                    if picked:
                        for a in picked:
                            a["category"] = category
                        per_outlet.append(picked)
                except Exception as e:
                    logger.error("Category feed %s failed: %s", name, e)
            out: List[dict] = []
            for i in range(max((len(p) for p in per_outlet), default=0)):
                for bucket in per_outlet:
                    if i < len(bucket):
                        out.append(bucket[i])
                    if len(out) >= limit:
                        return out[:limit]
            if out:
                return out[:limit]
        return self._fetch_search(category, region, limit)

    def fetch_region(self, region: str, limit: int = 30) -> List[dict]:
        return self.fetch_latest(region, limit)
