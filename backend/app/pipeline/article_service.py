# Article profile: structured understanding before any classification.
import re
from typing import Optional
from urllib.parse import urlparse

from .claims import NUMBER, DATE, ENTITY

QUOTED = re.compile(r"[\"“]([^\"”]{8,160})[\"”]")
MONEY = re.compile(r"[₹$€£]\s?[\d,]+(?:\.\d+)?")
STAT = re.compile(r"\d+(?:\.\d+)?\s?(%|percent|year|years|people|cases|deaths|crore|lakh|million|billion)", re.I)
URL_RE = re.compile(r"https?://\S+")


def profile(text: str, title: Optional[str] = None, source_url: Optional[str] = None) -> dict:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.replace("\n", " ")) if s.strip()]
    people = sorted({e for e in ENTITY.findall(text) if e.istitle() and len(e.split()) <= 3})[:10]
    orgs = sorted({re.split(r"\b(?:said|announced|published|confirmed|denied|reported)\b", o)[0][:48].strip() for o in re.findall(r"\b(?:Ministry|Government|Department|Court|Commission|Committee|University|Institute|Company|Ltd|Inc|Corp|WHO|UN|RBI|Election Commission)[A-Za-z ]{0,30}", text)})[:10]
    dates = sorted({m.group(0) for m in DATE.finditer(text)})[:6]
    money = sorted({m.group(0) for m in MONEY.finditer(text)})[:6]
    stats = sorted({m.group(0) for m in STAT.finditer(text)})[:6]
    quotes = [q for q in QUOTED.findall(text)][:5]
    urls = URL_RE.findall(text)[:5]
    domain = ""
    if source_url and source_url.startswith("http"):
        domain = urlparse(source_url).netloc.lower().replace("www.", "")
    language = "en" if re.search(r"[a-zA-Z]{4,}", text) else None

    category = "general"
    low = text.lower()
    if any(w in low for w in ["election", "minister", "parliament", "party"]): category = "politics"
    elif any(w in low for w in ["market", "stock", "gdp", "inflation", "economy"]): category = "finance/economy"
    elif any(w in low for w in ["vaccine", "disease", "hospital", "health", "study"]): category = "health/science"
    elif any(w in low for w in ["earthquake", "flood", "storm", "fire", "accident"]): category = "disaster/event"
    elif any(w in low for w in ["arrest", "police", "crime", "court"]): category = "crime/legal"

    return {
        "headline": title,
        "body_chars": len(text),
        "sentence_count": len(sentences),
        "domain": domain,
        "language": language,
        "category": category,
        "people": people,
        "organizations": orgs,
        "dates": dates,
        "monetary_values": money,
        "statistics": stats,
        "quoted_statements": quotes,
        "embedded_urls": urls,
    }
