# Claim extraction: sentences that are factually checkable
import re
from typing import Optional

SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
NUMBER = re.compile(r"[₹$€]?\s?\d[\d,]*\.?\d*\s?(%|percent|crore|lakh|million|billion|thousand|kg|km)?", re.I)
ENTITY = re.compile(r"\b[A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*\b")
DATE = re.compile(r"\b(\d{1,2}\s(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s?\d{2,4}|\d{4}|today|yesterday|last\s\w+|next\s\w+|October|November|January|February|March|April|June|July|August|September|December)\b", re.I)
LOCATION_HINTS = {"india", "andhra", "pradesh", "delhi", "mumbai", "karnataka", "chennai", "hyderabad", "kolkata", "maharashtra", "tamil nadu", "usa", "uk", "china", "russia", "europe"}
CLAIM_VERBS = {"announc", "launch", "confirm", "deny", "release", "approve", "reject", "ban", "arrest", "declare", "revealed", "says", "said", "report", "claim", "introduce", "start", "implement", "pass", "sign", "warn", "alert", "scheme", "reward", "grant", "subsidy"}


CLAIM_TYPES = [
    ("Government announcement", ["government announced", "ministry announced", "government launched", "scheme", "policy announced"]),
    ("Political statement", ["minister said", "party said", "election", "parliament", "campaign"]),
    ("Scientific claim", ["study", "research", "scientists", "published", "journal"]),
    ("Medical claim", ["disease", "vaccine", "treatment", "hospital", "drug", "virus"]),
    ("Company announcement", ["company announced", "launched", "ceo", "product launch", "earnings"]),
    ("Crime report", ["arrested", "police", "crime", "murder", "theft", "fraud"]),
    ("Disaster/event", ["earthquake", "flood", "storm", "cyclone", "fire", "accident", "blast"]),
    ("Economic claim", ["gdp", "inflation", "economy", "growth rate", "employment"]),
    ("Financial claim", ["market", "stock", "shares", "rupee", "dollar", "profit", "revenue"]),
    ("Statistics", ["percent", "%", "million", "billion", "survey shows", "data shows"]),
    ("Quote", ["\"", "“", "said that", "stated"]),
    ("Legal claim", ["court", "verdict", "law", "regulation", "ruling", "filed"]),
]

IMPACT_KEYWORDS = {
    "political": ["election", "minister", "government", "policy", "parliament", "party"],
    "health": ["vaccine", "disease", "death", "virus", "hospital", "outbreak"],
    "financial": ["₹", "$", "crore", "lakh", "budget", "market", "inflation", "scheme"],
    "safety": ["earthquake", "flood", "fire", "attack", "blast", "accident", "warning"],
}


def claim_type(text: str) -> str:
    low = text.lower()
    for label, keys in CLAIM_TYPES:
        if any(k in low for k in keys):
            return label
    return "Other factual claim"


def _dedupe(claims: list) -> list:
    seen = set()
    out = []
    for c in claims:
        key = re.sub(r"\W+", "", c["claim_text"].lower())[:80]
        if key not in seen:
            seen.add(key)
            out.append(c)
    return out


def extract_claims(text: str, title: Optional[str] = None, max_claims: int = 7) -> list:
    sentences = [s.strip() for s in SENT_SPLIT.split(text) if len(s.split()) >= 5]
    scored = []
    for i, s in enumerate(sentences):
        low = s.lower()
        if low.startswith(("click here", "read also", "share", "follow us")):
            continue
        score = 0.0
        if NUMBER.search(s): score += 2.0
        if DATE.search(s): score += 1.5
        entities = list(dict.fromkeys(ENTITY.findall(s)))
        score += min(len(entities), 4) * 0.75
        if any(h in low for h in LOCATION_HINTS): score += 1.0
        if any(v in low for v in CLAIM_VERBS): score += 1.5
        if title and any(w in title.lower() for w in s.lower().split()[:4]): score += 3.0
        for group in IMPACT_KEYWORDS.values():
            if any(k in low for k in group): score += 1.0; break
        if low.endswith("?"): score -= 1.0
        if len(s.split()) > 45: score -= 0.5
        if score <= 0:
            continue
        scored.append((score, i, s, entities))
    scored.sort(key=lambda t: (t[0], -t[1]), reverse=True)
    claims = []
    for rank, (score, _, s, entities) in enumerate(scored[:max_claims]):
        claims.append({
            "claim_id": f"c{rank + 1}",
            "claim_text": s,
            "importance": round(min(score / 8.0, 1.0), 3),
            "entities": entities[:6],
            "numbers": [m.group(0).strip() for m in list(NUMBER.finditer(s))[:4]],
            "dates": DATE.findall(s)[:2],
            "locations": [h for h in LOCATION_HINTS if h in s.lower()][:3],
            "source_context": "body",
            "claim_type": claim_type(s),
        })
    if title and not claims:
        claims.append({"claim_id": "c1", "claim_text": title, "importance": 0.5, "entities": [], "numbers": [], "dates": [], "locations": [], "source_context": "headline", "claim_type": claim_type(title)})
    return _dedupe(claims)
