import asyncio
import html
import logging
import re
from typing import Any, Dict, List
from urllib.parse import urlparse

from ddgs import DDGS
from ddgs.exceptions import DDGSException, RatelimitException, TimeoutException

logger = logging.getLogger("kairo.web_search")

_SEARCH_TIMEOUT_SECONDS = 6
_MIN_RESULTS = 1
_MAX_RESULTS = 3
_MAX_QUERY_CHARS = 300
_MAX_TITLE_CHARS = 120
_MAX_SNIPPET_CHARS = 220

_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((?:https?://|www\.)[^)]+\)", re.IGNORECASE)
_RAW_URL_RE = re.compile(
    r"\b(?:https?://|www\.)[^\s<>\]\)\"']+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|net|io|dev|edu|gov|co|in|uk|ai)/\S*",
    re.IGNORECASE,
)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_STRIP_EMPTY_RE = re.compile(r"[`*~\u200b-\u200d\ufeff\ufffd]+|(?<!\w)#+|\(\s*\)|\[\s*\]")
_SEP_CHARS_RE = re.compile(r"[•▪▸►|]+")


def _truncate_text(text: str, max_chars: int) -> str:
    """Truncate text cleanly at a word boundary when exceeding max_chars."""
    if len(text) <= max_chars:
        return text
    cutoff = max(1, max_chars - 3)
    sliced = text[:cutoff].rstrip()
    last_space = sliced.rfind(" ")
    if last_space >= cutoff // 2:
        sliced = sliced[:last_space].rstrip()
    return f"{sliced}..."


def _sanitize_text(raw: Any, max_chars: int) -> str:
    """Strip URLs, HTML/markdown artifacts, and excess whitespace for clean TTS/LLM consumption."""
    if raw is None:
        return ""
    text = html.unescape(str(raw))
    text = _HTML_TAG_RE.sub(" ", text)
    text = _MD_LINK_RE.sub(r"\1", text)
    text = _RAW_URL_RE.sub("", text)
    text = _SEP_CHARS_RE.sub(" ", text)
    text = _STRIP_EMPTY_RE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    return _truncate_text(text, max_chars)


def _extract_source(href: Any, fallback: Any = "") -> str:
    """Extract a clean domain label (no scheme or path) for source attribution."""
    if isinstance(href, str) and href.strip():
        candidate = href.strip()
        if "://" not in candidate and candidate.lower().startswith("www."):
            candidate = f"https://{candidate}"
        try:
            parsed = urlparse(candidate)
            host = (parsed.netloc or "").split("@")[-1].split(":")[0].lower().strip(".")
            if host.startswith("www."):
                host = host[4:]
            if host:
                return _truncate_text(host, 64)
        except Exception:
            pass

    clean_fallback = _sanitize_text(fallback, 64)
    return clean_fallback or "web"


def _clamp_max_results(max_results: Any) -> int:
    """Clamp requested result count strictly within 1..3."""
    if max_results is None or isinstance(max_results, bool):
        return _MAX_RESULTS
    try:
        parsed = int(max_results)
    except (TypeError, ValueError):
        return _MAX_RESULTS
    return max(_MIN_RESULTS, min(_MAX_RESULTS, parsed))


def _classify_search_error(err: Exception) -> str:
    """Map ddgs/network exceptions to concise user-safe error messages."""
    if isinstance(err, RatelimitException):
        return "Web search is temporarily rate-limited. Please try again in a moment."
    if isinstance(err, (TimeoutException, TimeoutError)):
        return "Web search timed out. Please try again."

    msg_lower = str(err).lower()
    if any(tok in msg_lower for tok in ("ratelimit", "rate limit", "202", "429", "too many requests")):
        return "Web search is temporarily rate-limited. Please try again in a moment."
    if "timeout" in msg_lower or "timed out" in msg_lower:
        return "Web search timed out. Please try again."
    if "no results" in msg_lower:
        return "No web search results were found for that query."
    return "Web search failed due to a network or search provider error."


def search_web(query: str, max_results: int = 3) -> Dict[str, Any]:
    """
    Execute a zero-key DuckDuckGo web search via ddgs with strict timeout and output bounds.
    Never raises unhandled exceptions; returns compact structured payloads safe for LLM & TTS.
    """
    if not isinstance(query, str):
        return {"status": "error", "message": "Search query must be a non-empty string."}

    cleaned_query = re.sub(r"\s+", " ", query).strip()[:_MAX_QUERY_CHARS].strip()
    if not cleaned_query:
        return {"status": "error", "message": "Search query cannot be empty."}

    clamped_max = _clamp_max_results(max_results)

    try:
        with DDGS(timeout=_SEARCH_TIMEOUT_SECONDS) as client:
            raw_results = client.text(query=cleaned_query, max_results=clamped_max)
    except (RatelimitException, TimeoutException, DDGSException, TimeoutError, Exception) as err:
        err_message = _classify_search_error(err)
        logger.warning(f"Web search failed for query '{cleaned_query}': {err}")
        return {"status": "error", "message": err_message}

    if not raw_results:
        return {"status": "error", "message": "No web search results were found for that query."}

    compact_results: List[Dict[str, str]] = []
    for item in raw_results:
        if not isinstance(item, dict):
            continue
        title = _sanitize_text(item.get("title"), _MAX_TITLE_CHARS)
        snippet = _sanitize_text(item.get("body") or item.get("snippet") or "", _MAX_SNIPPET_CHARS)
        if not title and not snippet:
            continue
        source = _extract_source(item.get("href") or item.get("url"), item.get("source"))
        compact_results.append(
            {
                "title": title,
                "snippet": snippet,
                "source": source,
            }
        )
        if len(compact_results) >= clamped_max:
            break

    if not compact_results:
        return {"status": "error", "message": "No web search results were found for that query."}

    return {
        "status": "success",
        "query": cleaned_query,
        "results": compact_results,
    }


async def search_web_async(query: str, max_results: int = 3) -> Dict[str, Any]:
    """Non-blocking async wrapper around search_web via asyncio.to_thread."""
    return await asyncio.to_thread(search_web, query, max_results)
