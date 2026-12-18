# Claim vs evidence comparison.
# Uses a transformer NLI model when available (transformers + torch installed),
# otherwise falls back to an explicit, deterministic lexical heuristic that is
# clearly labeled as a fallback — never presented as a real NLI result.
import re
from typing import Optional

NEGATIONS = {"not", "no", "never", "denies", "denied", "false", "fake", "debunked", "hoax", "misleading", "no such", "did not", "isn't", "wasn't", "cannot", "without"}
SUPPORT_WORDS = {"confirmed", "confirms", "announced", "announces", "launched", "launches", "approved", "approves", "official", "verified", "true", "real", "yes"}
CONTRADICT_WORDS = {"denied", "denies", "false", "debunked", "hoax", "no such", "did not", "not announced", "misleading", "fake", "incorrect", "rejects", "refutes"}


_WIN_RE = re.compile(r"\b([A-Z][\w']*(?:\s+(?:of|the|&|[A-Z][\w']*)){0,3})\s+(?:won|wins|beat|beats|defeated|defeats|defeat|crowned|lifted|clinched|secured)\b")


def _winner(text: str) -> Optional[str]:
    m = _WIN_RE.search(text or "")
    if not m:
        return None
    return re.sub(r"\s+", " ", m.group(1).strip().lower())


_STOP = {"the", "a", "an", "of", "in", "on", "at", "for", "to", "and", "or", "is", "as", "by", "with", "from", "after", "over", "new", "that", "this", "its", "it", "be", "are", "was", "were", "has", "have", "had"}
_PREDICATES = re.compile(r"\b(won|wins|win|beat|beats|defeated|defeats|defeat|defeating|crowned|lifted|clinched|secured|bans|banned|launches|launched|confirmed|confirms|denies|denied|announced|announces|found|discovered|approved|signed|arrested|killed|dies|died|elected|resigns|resigned|declares|declared|rejects|refutes|false|fake)\b", re.I)


def _toks(s: str) -> set:
    return {t for t in re.findall(r"[a-z0-9]+", s.lower()) if t not in _STOP}


def _stem_verb(v: str) -> str:
    for stem, forms in (
        ("win", ("won", "wins", "win")),
        ("beat", ("beat", "beats")),
        ("defeat", ("defeat", "defeats", "defeated", "defeating")),
        ("crown", ("crowned", "crowns")),
        ("lift", ("lifted", "lifts")),
        ("clinch", ("clinched", "clinches")),
        ("secure", ("secured", "secures")),
        ("ban", ("ban", "bans", "banned")),
        ("launch", ("launch", "launches", "launched")),
        ("confirm", ("confirm", "confirms", "confirmed")),
        ("deny", ("deny", "denies", "denied")),
        ("announce", ("announce", "announces", "announced")),
        ("find", ("find", "finds", "found")),
        ("discover", ("discover", "discovers", "discovered")),
        ("approve", ("approve", "approves", "approved")),
        ("sign", ("sign", "signs", "signed")),
        ("arrest", ("arrest", "arrests", "arrested")),
        ("kill", ("kill", "kills", "killed")),
        ("die", ("die", "dies", "died")),
        ("elect", ("elect", "elects", "elected")),
        ("resign", ("resign", "resigns", "resigned")),
        ("declare", ("declare", "declares", "declared")),
        ("reject", ("reject", "rejects", "rejected")),
        ("refute", ("refute", "refutes", "refuted")),
        ("false", ("false",)),
        ("fake", ("fake",)),
    ):
        if v in forms:
            return stem
    return v


_WB_CACHE: dict = {}


def _has_word(text: str, word: str) -> bool:
    """Word-boundary match — 'no' must not match the 'no' inside 'announced'."""
    pat = _WB_CACHE.get(word)
    if pat is None:
        pat = re.compile(r"\b" + re.escape(word) + r"\b", re.I)
        _WB_CACHE[word] = pat
    return bool(pat.search(text))


def _heuristic_compare(claim: str, evidence: str) -> dict:
    claim_tokens = _toks(claim)
    ev_tokens = _toks(evidence)
    overlap = len(claim_tokens & ev_tokens) / max(len(claim_tokens), 1)

    ev = evidence.lower()
    has_negation = any(_has_word(ev, n) for n in CONTRADICT_WORDS) or any(_has_word(ev, n) for n in NEGATIONS)
    has_support = any(_has_word(ev, w) for w in SUPPORT_WORDS)

    if overlap < 0.15:
        return {"label": "IRRELEVANT", "entailment": 0.05, "contradiction": 0.05, "neutral": 0.9, "method": "heuristic-fallback"}
    # Negation must be a real word in the evidence (e.g. 'debunked', 'fake',
    # 'denied'), never a substring accident.
    if has_negation and overlap >= 0.25:
        return {"label": "CONTRADICTS", "entailment": 0.1, "contradiction": round(0.6 + 0.3 * overlap, 3), "neutral": 0.2, "method": "heuristic-fallback"}
    # Same event, different winner/champion → the claim is false.
    w_claim, w_ev = _winner(claim), _winner(evidence)
    if w_claim and w_ev and w_claim not in w_ev and w_ev not in w_claim and overlap >= 0.5:
        return {"label": "CONTRADICTS", "entailment": 0.05, "contradiction": round(0.55 + 0.3 * overlap, 3), "neutral": 0.25, "method": "heuristic-fallback"}
    if has_support and overlap >= 0.3:
        return {"label": "SUPPORTS", "entailment": round(0.5 + 0.4 * overlap, 3), "contradiction": 0.05, "neutral": 0.3, "method": "heuristic-fallback"}
    # Evidence corroborates the claim only when it repeats the claim's core
    # predicate (won/banned/found/...) — a headline merely mentioning the same
    # topic with a different predicate is not support.
    claim_preds = {_stem_verb(m.group(0).lower()) for m in _PREDICATES.finditer(claim)}
    ev_preds = {_stem_verb(m.group(0).lower()) for m in _PREDICATES.finditer(evidence)}
    shares_predicate = bool(claim_preds & ev_preds)
    if shares_predicate and overlap >= 0.35:
        return {"label": "SUPPORTS", "entailment": round(0.45 + 0.4 * overlap, 3), "contradiction": 0.05, "neutral": 0.35, "method": "heuristic-fallback"}
    # Topically-related coverage that merely restates the claim without a
    # supporting predicate is weak corroboration (MENTIONS), not proof.
    if overlap >= 0.3:
        return {"label": "MENTIONS", "entailment": round(0.2 + 0.2 * overlap, 3), "contradiction": 0.05, "neutral": round(max(0.55, 0.8 - 0.3 * overlap), 3), "method": "heuristic-fallback"}
    return {"label": "UNCLEAR" if overlap >= 0.15 else "IRRELEVANT", "entailment": 0.1, "contradiction": 0.1, "neutral": 0.8, "method": "heuristic-fallback"}


_nli_pipeline = None
_nli_tried = False


def _get_nli():
    global _nli_pipeline, _nli_tried
    if _nli_tried:
        return _nli_pipeline
    _nli_tried = True
    try:
        from transformers import pipeline
        _nli_pipeline = pipeline("text-classification", model="roberta-large-mnli", top_k=None)
    except Exception:
        _nli_pipeline = None
    return _nli_pipeline


def compare(claim: str, evidence_text: str) -> dict:
    nli = _get_nli()
    if nli is not None:
        try:
            out = nli({"text": evidence_text[:512], "text_pair": claim[:512]})[0]
            scores = {o["label"].lower(): o["score"] for o in out}
            entailment = scores.get("entailment", 0.0)
            contradiction = scores.get("contradiction", 0.0)
            neutral = scores.get("neutral", 0.0)
            if entailment >= max(contradiction, neutral) and entailment > 0.5:
                label = "SUPPORTS"
            elif contradiction >= max(entailment, neutral) and contradiction > 0.5:
                label = "CONTRADICTS"
            elif neutral > 0.6:
                label = "MENTIONS"
            else:
                label = "UNCLEAR"
            return {"label": label, "entailment": round(entailment, 3), "contradiction": round(contradiction, 3), "neutral": round(neutral, 3), "method": "roberta-large-mnli"}
        except Exception:
            pass
    return _heuristic_compare(claim, evidence_text)
