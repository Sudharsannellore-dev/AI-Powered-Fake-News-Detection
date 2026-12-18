# Image resolution + validation for news articles.
#
# Resolution order (highest priority first):
#   1. featured / social-sharing image declared by the provider
#      (media:thumbnail, media:content, enclosure, GDELT socialimage)
#   2. image returned by the news provider
#   3. GDELT-associated article image (DOC 2.0 `socialimage`)
#   4. RSS media / enclosure image
#   5. Open Graph image scraped from the article page, only when safely retrievable
#   6. nothing — the client renders a neutral TruthScan placeholder
#
# Nothing is ever invented: no stock photography, no AI imagery, no random picks.
# Every candidate must survive validation (URL shape, reachability, content type,
# real pixel dimensions, byte size) before it reaches `NewsArticle.image_url`.
#
# Cost control:
#   * one probe per distinct image URL, one page fetch per distinct article URL
#   * results cached in memory *and* on disk, with separate TTLs for hits and misses
#   * article pages are read with a hard byte cap and images with a hard header cap,
#     so original full-resolution files are never downloaded
import json
import logging
import os
import re
import struct
import threading
import time
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import httpx

logger = logging.getLogger("truthscan.news")

# Google News RSS links are encoded redirects; resolve them once so the real
# article URL (and its Open Graph image) can be used downstream.
_GN_URL_CACHE: Dict[str, Optional[str]] = {}
_GN_URL_LOCK = threading.Lock()


def decode_google_news_url(url: Optional[str]) -> Optional[str]:
    if not url or "news.google.com" not in url:
        return url
    with _GN_URL_LOCK:
        if url in _GN_URL_CACHE:
            return _GN_URL_CACHE[url]
    real = None
    try:
        from googlenewsdecoder import new_decoderv1
        result = new_decoderv1(url)
        if isinstance(result, dict) and result.get("status") and result.get("decoded_url"):
            real = result["decoded_url"]
    except Exception as e:
        logger.debug("google news decode failed: %s", e)
    with _GN_URL_LOCK:
        _GN_URL_CACHE[url] = real
    return real


# ---------------------------------------------------------------- thresholds
MIN_WIDTH = 200          # px — below this a "thumbnail" is really an icon
MIN_HEIGHT = 120
MIN_BYTES = 3000         # blank / spacer images are almost always far smaller
MAX_ASPECT = 8.0         # banners, sprite strips and sidebars are not card images
MIN_ASPECT = 0.15
HEADER_PROBE_BYTES = 65536   # enough to walk a JPEG to its SOF marker
PAGE_PROBE_BYTES = 400_000   # og:image lives in <head>; never read whole articles

POSITIVE_TTL = 14 * 86400   # a known-good image URL stays trusted for two weeks
NEGATIVE_TTL = 3 * 86400    # a known-bad URL is not re-probed for three days
PAGE_TTL = 6 * 3600         # scraped article pages are only interesting for hours

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 TruthScan/2.0"
)

# ------------------------------------------------------------------- ranking
# Lower tier wins. Logos sit far below real article imagery so an outlet logo is
# only ever used when nothing better survived validation.
TIER_SOCIAL = 10     # featured / social-sharing image declared upstream
TIER_GDELT = 10      # GDELT DOC 2.0 socialimage (also a social-sharing image)
TIER_RSS = 12        # RSS media:thumbnail / media:content / enclosure
TIER_OG = 14         # Open Graph / Twitter card scraped from the article page
TIER_JSONLD = 16     # schema.org image inside JSON-LD
TIER_INLINE = 24     # a picture inside the article body — relevant, last resort
TIER_LOGO = 40       # outlet logo / icon / sprite / avatar

# Branding detection. Strong hints are matched anywhere in the URL; weaker ones only
# against the filename, because CDN path segments routinely contain words like
# "default" (NPR's `brightspotcdn.com/dims3/default/...`) that say nothing about the
# picture itself.
LOGO_PATH_HINTS = ("logo", "sprite", "favicon", "brandmark", "wordmark", "watermark", "placeholder")
LOGO_FILE_HINTS = (
    "logo", "sprite", "favicon", "icon", "avatar", "badge", "watermark",
    "brandmark", "wordmark", "placeholder", "default", "noimage", "no-image",
    "facebook-default", "share-card", "social-card", "_tile", "-tile-",
    "-network-", "_sq-", "-square",
)

TRACKING_HINTS = (
    "1x1", "1pixel", "pixel.gif", "pixel.png", "spacer.gif", "spacer.png",
    "blank.gif", "blank.png", "blank.svg", "clear.gif", "transparent.gif",
    "transparent.png", "dot.gif", "empty.gif", "empty.png", "spacer",
    "beacon", "doubleclick", "google-analytics", "googletagmanager",
    "pixelify", "impression", "hit.gif", "count.gif", "/stat", "stats.php",
    "track/", "tracking", "analytics", "telemetry", "scorecardresearch",
)

RASTER_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".avif", ".jpe")
RASTER_CTYPE = (
    "image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif",
    "image/bmp", "image/avif", "image/x-icon", "image/vnd.microsoft.icon",
)
OCTET_CTYPE = ("application/octet-stream", "binary/octet-stream", "")

# Hosts that serve nothing but tracking beacons or channel logos.
_LOGO_ONLY_HOSTS = ("doubleclick.net", "googlesyndication.com", "google-analytics.com")

_LOCK = threading.Lock()
_IMAGE_CACHE: Dict[str, dict] = {}   # image url -> {ok, w, h, bytes, ts}
_PAGE_CACHE: Dict[str, dict] = {}    # article url -> {images: [...], ts}
_CACHE_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "image_cache.json")
_stats = {"probes": 0, "page_fetches": 0, "hits": 0, "misses": 0, "rejected": 0}


# ------------------------------------------------------------------ utilities
def _host(url: str) -> str:
    try:
        return urlparse(url).netloc.lower()
    except Exception:
        return ""


def is_safe_url(url: Optional[str]) -> bool:
    """Reject anything that is not plain public http(s) media."""
    if not url or not isinstance(url, str):
        return False
    url = url.strip()
    if len(url) > 2048 or any(ch.isspace() for ch in url):
        return False
    try:
        p = urlparse(url)
    except Exception:
        return False
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    host = p.hostname.lower()
    if host in ("localhost", "0.0.0.0", "::1") or host.endswith(".local") or host.endswith(".internal"):
        return False
    if re.match(r"^127\.", host) or re.match(r"^10\.", host) or re.match(r"^192\.168\.", host):
        return False
    if re.match(r"^169\.254\.", host) or re.match(r"^172\.(1[6-9]|2\d|3[01])\.", host):
        return False
    return True


def absolutize(url: Optional[str], base: Optional[str] = None) -> Optional[str]:
    if not url or not isinstance(url, str):
        return None
    url = url.strip().replace("&amp;", "&")
    if url.startswith("//"):
        url = "https:" + url
    if base:
        url = urljoin(base, url)
    return url if is_safe_url(url) else None


def looks_like_tracking(url: str) -> bool:
    low = url.lower()
    path = urlparse(low).path
    name = path.rsplit("/", 1)[-1]
    if any(h in low for h in TRACKING_HINTS):
        return True
    # "/foo/12345.gif" style numeric id with no descriptive name is usually a beacon
    stem = name.rsplit(".", 1)[0]
    if re.fullmatch(r"[\d\-_]{1,24}", stem) and any(h in low for h in ("pixel", "stat", "beacon", "count", "hit", "track")):
        return True
    return False


def looks_like_logo(url: str) -> bool:
    """True for outlet branding and generic share cards rather than real photos."""
    low = url.lower()
    if any(h in low for h in LOGO_PATH_HINTS):
        return True
    name = urlparse(low).path.rsplit("/", 1)[-1]
    return any(h in name for h in LOGO_FILE_HINTS)


def looks_like_image_url(url: str) -> bool:
    low = urlparse(url).path.lower()
    return low.endswith(RASTER_EXT)


# ------------------------------------------------------------------ resizing
# Publisher CDNs expose fixed renditions. The URL a feed hands us is usually the
# smallest one they publish (BBC's RSS points at a 240px thumbnail), which looks
# broken in a card that is ~700px wide. These rewrites ask the CDN for a sensible
# card rendition instead — still far smaller than the original full-resolution file.
#
# Signed CDNs (i.guim.co.uk) are deliberately left alone: their `s=` parameter is a
# hash of the query string, so changing `width` would invalidate the signature.
TARGET_WIDTH = 760
MAX_WIDTH = 1800             # anything wider is wasted bytes on a ~700px card
_BBC_WIDTH_RE = re.compile(r"(bbci\.co\.uk/(?:news|ace|ws-images)/(?:standard/)?)\d+(?=[/?]|$)", re.I)
_WIDTH_PARAM_RE = re.compile(r"([?&]width=)\d+", re.I)
_APPEND_WIDTH_HOSTS = ("brightspotcdn.com", "media.npr.org")


def retarget(url: str, width: int = TARGET_WIDTH) -> Optional[str]:
    """Ask a publisher CDN for a specific rendition of the same photograph.

    Used both ways: RSS frequently ships a 240px thumbnail that looks broken at card
    size, and outlets just as frequently publish a 4800px original that is wasteful
    to download. Signed CDNs (i.guim.co.uk) are left alone — their `s=` parameter
    hashes the query string, so changing `width` would invalidate the signature.
    """
    if not url:
        return None
    low = url.lower()
    try:
        if "bbci.co.uk" in low or "bbc.com" in low:
            new = _BBC_WIDTH_RE.sub(lambda m: m.group(1) + str(width), url, count=1)
            return new if new != url else None
        if "media.guardianapis.com" in low:
            new = _WIDTH_PARAM_RE.sub(lambda m: m.group(1) + str(width), url, count=1)
            return new if new != url else None
        if any(h in low for h in _APPEND_WIDTH_HOSTS):
            if _WIDTH_PARAM_RE.search(url):
                new = _WIDTH_PARAM_RE.sub(lambda m: m.group(1) + str(width), url, count=1)
                return new if new != url else None
            sep = "&" if "?" in url else "?"
            return f"{url}{sep}width={width}"
    except Exception:
        return None
    return None


def resize(url: str, actual_width: Optional[int] = None, target: int = TARGET_WIDTH) -> str:
    """Return the best rendition of `url` for a card, or the original untouched."""
    if actual_width is None:
        return url
    if target <= actual_width <= MAX_WIDTH:
        return url
    return retarget(url, target) or url


# ------------------------------------------------------------ header sniffing
def _sniff_png(b: bytes) -> Optional[Tuple[int, int]]:
    if len(b) >= 24 and b[:8] == b"\x89PNG\r\n\x1a\n" and b[12:16] == b"IHDR":
        w, h = struct.unpack(">II", b[16:24])
        return int(w), int(h)
    return None


def _sniff_gif(b: bytes) -> Optional[Tuple[int, int]]:
    if len(b) >= 10 and b[:6] in (b"GIF87a", b"GIF89a"):
        w, h = struct.unpack("<HH", b[6:10])
        return int(w), int(h)
    return None


def _sniff_jpeg(b: bytes) -> Optional[Tuple[int, int]]:
    if len(b) < 4 or b[:2] != b"\xff\xd8":
        return None
    i = 2
    n = len(b)
    while i + 9 < n:
        if b[i] != 0xFF:
            i += 1
            continue
        marker = b[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        if marker == 0xD9 or marker == 0xDA:
            break
        if i + 4 > n:
            break
        seglen = struct.unpack(">H", b[i + 2:i + 4])[0]
        # SOF0..SOF15, excluding DHT (C4), JPG (C8) and DAC (CC)
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if i + 9 <= n:
                h, w = struct.unpack(">HH", b[i + 5:i + 9])
                return int(w), int(h)
            break
        i += 2 + seglen
    return None


def _sniff_webp(b: bytes) -> Optional[Tuple[int, int]]:
    if len(b) < 30 or b[:4] != b"RIFF" or b[8:12] != b"WEBP":
        return None
    chunk = b[12:16]
    try:
        if chunk == b"VP8 ":
            w, h = struct.unpack("<HH", b[26:30])
            return int(w & 0x3FFF), int(h & 0x3FFF)
        if chunk == b"VP8L":
            bits = struct.unpack("<I", b[21:25])[0]
            return int((bits & 0x3FFF) + 1), int(((bits >> 14) & 0x3FFF) + 1)
        if chunk == b"VP8X":
            w = int.from_bytes(b[24:27], "little") + 1
            h = int.from_bytes(b[27:30], "little") + 1
            return w, h
    except Exception:
        return None
    return None


def _sniff_bmp(b: bytes) -> Optional[Tuple[int, int]]:
    if len(b) >= 26 and b[:2] == b"BM":
        w, h = struct.unpack("<ii", b[18:26])
        return abs(int(w)), abs(int(h))
    return None


def _sniff_avif(b: bytes) -> Optional[Tuple[int, int]]:
    if len(b) < 32 or b[4:8] != b"ftyp" or b[8:12] not in (b"avif", b"avis"):
        return None
    # Walk top-level boxes looking for the ispe payload.
    i = 0
    n = len(b)
    while i + 8 <= n:
        size = struct.unpack(">I", b[i:i + 4])[0]
        btype = b[i + 4:i + 8]
        if btype == b"ispe" and i + 20 <= n:
            h, w = struct.unpack(">II", b[i + 12:i + 20])
            return int(w), int(h)
        if size <= 0:
            break
        i += size
    return None


def sniff(buf: bytes) -> Optional[Tuple[int, int, str]]:
    """Return (width, height, format) for raster images, else None."""
    for fn, fmt in (
        (_sniff_png, "png"),
        (_sniff_jpeg, "jpeg"),
        (_sniff_gif, "gif"),
        (_sniff_webp, "webp"),
        (_sniff_bmp, "bmp"),
        (_sniff_avif, "avif"),
    ):
        try:
            dims = fn(buf)
        except Exception:
            dims = None
        if dims and dims[0] and dims[1]:
            return dims[0], dims[1], fmt
    return None


# ------------------------------------------------------------- disk cache I/O
def _load_cache():
    try:
        with open(_CACHE_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return
    now = time.time()
    for key, entry in (raw.get("images") or {}).items():
        if isinstance(entry, dict) and now - entry.get("ts", 0) < (POSITIVE_TTL if entry.get("ok") else NEGATIVE_TTL):
            _IMAGE_CACHE[key] = entry
    for key, entry in (raw.get("pages") or {}).items():
        if isinstance(entry, dict) and now - entry.get("ts", 0) < PAGE_TTL:
            _PAGE_CACHE[key] = entry


def _save_cache():
    now = time.time()
    images = {k: v for k, v in _IMAGE_CACHE.items()
              if now - v.get("ts", 0) < (POSITIVE_TTL if v.get("ok") else NEGATIVE_TTL)}
    pages = {k: v for k, v in _PAGE_CACHE.items() if now - v.get("ts", 0) < PAGE_TTL}
    # Bound the on-disk footprint; drop the oldest entries first.
    def trim(d, cap):
        if len(d) <= cap:
            return d
        return dict(sorted(d.items(), key=lambda kv: kv[1].get("ts", 0), reverse=True)[:cap])

    payload = {"images": trim(images, 4000), "pages": trim(pages, 2000), "saved_at": now}
    tmp = _CACHE_FILE + ".tmp"
    try:
        os.makedirs(os.path.dirname(_CACHE_FILE), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f)
        os.replace(tmp, _CACHE_FILE)
    except Exception as e:
        logger.warning("image cache persist failed: %s", e)


try:
    _load_cache()
except Exception as e:  # pragma: no cover - defensive
    logger.warning("image cache load failed: %s", e)


# ------------------------------------------------------------------ validation
def validate(url: str, timeout: float = 5.0) -> Optional[dict]:
    """Confirm a URL really serves a usable raster image.

    Returns {"url", "width", "height", "bytes"} on success, None otherwise.
    Only the image header is read — the body is never fully downloaded.
    """
    if not is_safe_url(url):
        return None
    with _LOCK:
        cached = _IMAGE_CACHE.get(url)
    if cached is not None:
        _stats["hits"] += 1
        return dict(cached, url=url) if cached.get("ok") else None

    _stats["probes"] += 1
    if looks_like_tracking(url):
        logger.debug("reject tracking pixel: %s", url)
        _remember(url, {"ok": False, "reason": "tracking"})
        return None

    headers = {"User-Agent": USER_AGENT, "Accept": "image/*,*/*;q=0.8", "Accept-Encoding": "identity"}
    buf = b""
    ctype = ""
    declared = None
    try:
        with httpx.Client(follow_redirects=True, timeout=timeout) as client:
            with client.stream("GET", url, headers=headers) as resp:
                if resp.status_code >= 400:
                    _remember(url, {"ok": False, "reason": f"http {resp.status_code}"})
                    return None
                ctype = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
                declared = resp.headers.get("content-length")
                if declared and declared.isdigit() and int(declared) < MIN_BYTES:
                    _remember(url, {"ok": False, "reason": "too small"})
                    return None
                # Read just enough to reach the dimensions block. JPEG keeps them in a
                # segment that can sit behind a large EXIF/ICC header, so allow a
                # second read before giving up — never the whole file.
                dims = None
                for _ in range(2):
                    for chunk in resp.iter_bytes(HEADER_PROBE_BYTES):
                        buf += chunk
                        break
                    dims = sniff(buf)
                    if dims:
                        break
                resp.close()
    except Exception as e:
        logger.debug("image probe failed %s: %s", url, e)
        _remember(url, {"ok": False, "reason": "unreachable"})
        return None

    if len(buf) < 64:
        _remember(url, {"ok": False, "reason": "empty body"})
        return None

    if not dims:
        _remember(url, {"ok": False, "reason": "not a raster image"})
        return None
    w, h, fmt = dims

    if ctype and ctype not in RASTER_CTYPE and ctype not in OCTET_CTYPE:
        if ctype not in ("image/svg+xml", "application/xml", "text/xml"):
            _remember(url, {"ok": False, "reason": f"content-type {ctype}"})
            return None

    if w < MIN_WIDTH or h < MIN_HEIGHT:
        _remember(url, {"ok": False, "reason": f"tiny {w}x{h}"})
        return None
    ratio = w / float(h)
    if ratio > MAX_ASPECT or ratio < MIN_ASPECT:
        _remember(url, {"ok": False, "reason": f"bad aspect {w}x{h}"})
        return None
    if len(buf) < MIN_BYTES and (declared is None or not declared.isdigit() or int(declared) < MIN_BYTES):
        # Header alone is small but the declared/streamed size is unknown — allow
        # formats whose header is large (JPEG tables) but reject obvious stubs.
        if fmt in ("png", "gif", "bmp"):
            _remember(url, {"ok": False, "reason": "blank image"})
            return None

    size = int(declared) if (declared and declared.isdigit()) else len(buf)
    entry = {"ok": True, "width": w, "height": h, "bytes": size, "format": fmt}
    _remember(url, entry)
    logger.info("IMAGE ok %s %sx%s %sB %s", fmt, w, h, size, url[:100])
    return dict(entry, url=url)


def _remember(url: str, entry: dict):
    entry["ts"] = time.time()
    with _LOCK:
        _IMAGE_CACHE[url] = entry
        if not entry.get("ok"):
            _stats["misses"] += 1
            _stats["rejected"] += 1
        if len(_IMAGE_CACHE) % 50 == 0:
            threading.Thread(target=_save_cache, daemon=True).start()


# --------------------------------------------------------- page image scraping
_SOCIAL_PROPS = (
    ("property", "og:image:secure_url"),
    ("property", "og:image:url"),
    ("property", "og:image"),
    ("name", "og:image"),
    ("name", "twitter:image"),
    ("name", "twitter:image:src"),
)


def _jsonld_images(blob, out: List[str], depth: int = 0):
    if depth > 6:
        return
    if isinstance(blob, dict):
        for key, value in blob.items():
            if key in ("image", "thumbnailUrl", "thumbnailurl", "logo") and isinstance(value, str):
                out.append(value)
            elif key in ("image", "thumbnailUrl") and isinstance(value, dict):
                url = value.get("url") or value.get("contentUrl")
                if isinstance(url, str):
                    out.append(url)
            elif key in ("image", "thumbnailUrl") and isinstance(value, list):
                for item in value[:3]:
                    if isinstance(item, str):
                        out.append(item)
                    elif isinstance(item, dict) and isinstance(item.get("url"), str):
                        out.append(item["url"])
            else:
                _jsonld_images(value, out, depth + 1)
    elif isinstance(blob, list):
        for item in blob[:12]:
            _jsonld_images(item, out, depth + 1)


def candidates_from_html(html: str, base_url: str) -> List[dict]:
    """Extract image candidates from an article page, in priority order."""
    try:
        from bs4 import BeautifulSoup
    except Exception:
        return _candidates_from_html_regex(html, base_url)
    out: List[dict] = []
    try:
        soup = BeautifulSoup(html, "html.parser")
    except Exception:
        return []

    for script in soup.find_all("script", attrs={"type": re.compile(r"ld\+json", re.I)}):
        raw = script.string or script.get_text() or ""
        for blob in _iter_json_blobs(raw):
            found: List[str] = []
            _jsonld_images(blob, found)
            for u in found:
                out.append({"url": u, "tier": TIER_JSONLD})

    for attr, value in _SOCIAL_PROPS:
        tag = soup.find("meta", attrs={attr: value}) or soup.find("meta", attrs={"property": value}) or soup.find("meta", attrs={"name": value})
        if tag and tag.get("content"):
            out.append({"url": tag["content"], "tier": TIER_OG})

    link = soup.find("link", attrs={"rel": lambda v: v and "image_src" in (v if isinstance(v, list) else [v])})
    if link and link.get("href"):
        out.append({"url": link["href"], "tier": TIER_OG})

    # A picture from the body is a genuine article photo, just lower confidence.
    body = soup.find("article") or soup.find("main") or soup.body or soup
    for img in body.find_all("img")[:4]:
        src = img.get("src") or img.get("data-src") or img.get("data-original")
        if not src and img.get("srcset"):
            src = img["srcset"].split(",")[0].strip().split(" ")[0]
        if src:
            out.append({"url": src, "tier": TIER_INLINE})

    return finalise_candidates(out, base_url)


def _iter_json_blobs(raw: str):
    raw = (raw or "").strip()
    if not raw:
        return
    try:
        yield json.loads(raw)
        return
    except Exception:
        pass
    for match in re.finditer(r"\{.*\}", raw, re.S):
        try:
            yield json.loads(match.group(0))
        except Exception:
            continue


def _candidates_from_html_regex(html: str, base_url: str) -> List[dict]:
    out: List[dict] = []
    for pattern in (
        r'<meta[^>]+(?:property|name)=["\'](?:og:image(?::secure_url|:url)?|twitter:image(?::src)?)["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image(?::secure_url|:url)?|twitter:image(?::src)?)["\']',
    ):
        for m in re.finditer(pattern, html, re.I):
            out.append({"url": m.group(1), "tier": TIER_OG})
    for m in re.finditer(r'<link[^>]+rel=["\'][^"\']*image_src[^"\']*["\'][^>]+href=["\']([^"\']+)["\']', html, re.I):
        out.append({"url": m.group(1), "tier": TIER_OG})
    return finalise_candidates(out, base_url)


def finalise_candidates(raw: List[dict], base_url: str) -> List[dict]:
    seen = set()
    out = []
    for item in raw:
        url = absolutize(item.get("url"), base_url)
        if not url or url in seen:
            continue
        seen.add(url)
        tier = item.get("tier", TIER_INLINE)
        if any(h in _host(url) for h in _LOGO_ONLY_HOSTS) or looks_like_logo(url):
            # Branding and generic share cards are demoted, never dropped: a logo
            # is still better than nothing if it is genuinely all the outlet offers.
            tier = TIER_LOGO
        elif looks_like_tracking(url):
            continue
        out.append({"url": url, "tier": tier})
    out.sort(key=lambda c: c["tier"])
    return out


def page_candidates(article_url: str, timeout: float = 5.0) -> List[dict]:
    """Scrape og:image / twitter:image / JSON-LD / lead picture for one article."""
    if not is_safe_url(article_url):
        return []
    with _LOCK:
        cached = _PAGE_CACHE.get(article_url)
    if cached is not None:
        return cached.get("images") or []

    _stats["page_fetches"] += 1
    html = ""
    try:
        headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml", "Accept-Encoding": "identity"}
        with httpx.Client(follow_redirects=True, timeout=timeout) as client:
            with client.stream("GET", article_url, headers=headers) as resp:
                if resp.status_code >= 400 or "html" not in (resp.headers.get("content-type") or "").lower():
                    return []
                for chunk in resp.iter_bytes(PAGE_PROBE_BYTES):
                    html = (chunk if isinstance(chunk, str) else chunk.decode("utf-8", "replace"))
                    break
                resp.close()
    except Exception as e:
        logger.debug("page fetch failed %s: %s", article_url, e)
        return []

    images = candidates_from_html(html, article_url)
    if images:
        logger.info("PAGE og-images=%s %s", len(images), article_url[:110])
    with _LOCK:
        _PAGE_CACHE[article_url] = {"images": images, "ts": time.time()}
    return images


# ------------------------------------------------------------- cluster picking
def rank(candidates: List[dict]) -> List[dict]:
    """Best candidate first: priority tier, then biggest picture, logos last."""
    return sorted(candidates, key=lambda c: (c.get("tier", TIER_INLINE), -c.get("area", 0)))


def resolve(candidates: List[dict], probe: bool = True, target: int = TARGET_WIDTH) -> Optional[str]:
    """Validate candidates in priority order and return the first usable URL.

    Logo-tier candidates (outlet branding, generic share cards, network tiles) are
    never returned: they are not pictures *of the article*, and showing one would
    misrepresent coverage. When only branding is available the answer is None and
    the client draws the neutral TruthScan placeholder instead.
    """
    for cand in rank(candidates):
        url = cand.get("url")
        if not is_safe_url(url):
            continue
        if cand.get("tier", TIER_INLINE) >= TIER_LOGO:
            logger.debug("skip branding candidate: %s", url)
            continue
        if not probe:
            return url
        info = validate(url)
        if info:
            best = resize(url, info.get("width"), target)
            if best != url and validate(best):
                return best
            return url
        logger.debug("candidate rejected: %s", url)
    return None


def stats() -> dict:
    return dict(_stats)


def persist() -> None:
    _save_cache()
