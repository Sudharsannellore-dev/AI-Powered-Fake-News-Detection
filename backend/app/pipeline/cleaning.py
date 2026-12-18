# Pipeline stages 2-4: cleaning, normalization, tokenization
import re
import unicodedata

URL_RE = re.compile(r"https?://\S+")
NON_ALPHA_RE = re.compile(r"[^a-z0-9\s.,!?'-]")
WS_RE = re.compile(r"\s+")

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "if", "then", "else", "when", "at", "from",
    "by", "on", "off", "for", "in", "out", "over", "under", "again", "further", "to",
    "of", "is", "was", "are", "were", "be", "been", "being", "it", "this", "that",
    "with", "as", "its", "it's", "he", "she", "they", "we", "you", "i",
}


def clean(text: str) -> str:
    text = text.lower()
    text = URL_RE.sub(" ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = NON_ALPHA_RE.sub(" ", text)
    return WS_RE.sub(" ", text).strip()


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return WS_RE.sub(" ", text.strip())


def tokenize(text: str, remove_stopwords: bool = True) -> list:
    tokens = [t for t in text.split() if not remove_stopwords or t not in STOPWORDS]
    return tokens


def preprocess(text: str) -> str:
    return " ".join(tokenize(normalize(clean(text))))
