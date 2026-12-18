# Pipeline stage 1: extraction
import io
import re
from html import unescape

import httpx
from bs4 import BeautifulSoup

from ..config import ALLOWED_EXTENSIONS, MAX_FILE_SIZE_MB, URL_TIMEOUT_S


class ExtractionError(Exception):
    pass


def extract_from_text(text: str) -> dict:
    if not text or not text.strip():
        raise ExtractionError("Text is empty.")
    first_line = next((l.strip() for l in text.splitlines() if l.strip()), "")
    first_sentence = re.split(r"(?<=[.!?])\s+", text.strip())[0] if text.strip() else ""
    title = first_line if 3 <= len(first_line.split()) <= 20 else (first_sentence if 3 <= len(first_sentence.split()) <= 25 else None)
    return {"text": text, "source": "text", "title": title, "word_count": len(text.split())}


def extract_from_url(url: str) -> dict:
    if not url or not re.match(r"^https?://[^\s]+\.[^\s]+", url.strip()):
        raise ExtractionError("That does not look like a valid URL.")
    try:
        resp = httpx.get(url.strip(), timeout=URL_TIMEOUT_S, follow_redirects=True,
                         headers={"User-Agent": "TruthScan/1.0 (+https://truthscan.example)"})
        resp.raise_for_status()
    except httpx.HTTPError:
        raise ExtractionError("Could not fetch the URL. Check that it is public and correct.")
    soup = BeautifulSoup(resp.text, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    title = soup.title.string.strip() if soup.title and soup.title.string else None
    paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
    body = "\n".join(p for p in paragraphs if len(p.split()) > 3)
    if not body.strip():
        raise ExtractionError("No readable article text found at that URL.")
    return {"text": body, "source": url.strip(), "title": title, "word_count": len(body.split())}


def extract_from_file(filename: str, data: bytes) -> dict:
    if len(data) > MAX_FILE_SIZE_MB * 1024 * 1024:
        raise ExtractionError(f"File exceeds the {int(MAX_FILE_SIZE_MB)} MB limit.")
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise ExtractionError(f"Unsupported file type '{ext or 'unknown'}'. Use PDF, TXT, or DOCX.")
    try:
        if ext == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
        elif ext == ".docx":
            import docx
            doc = docx.Document(io.BytesIO(data))
            text = "\n".join(p.text for p in doc.paragraphs)
        else:
            text = data.decode("utf-8", errors="ignore")
    except Exception:
        raise ExtractionError("Could not read that file. It may be corrupted or password-protected.")
    if not text.strip():
        raise ExtractionError("The file contains no readable text.")
    return {"text": unescape(text), "source": filename, "title": filename, "word_count": len(text.split())}
