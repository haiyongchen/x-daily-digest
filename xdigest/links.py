"""Share-link recognition.

Links are taken from fields the inbox already contains. This module
does not fetch them and does not read third-party ranking sites.
Accepted targets are https://x.ai/bot/... (and /bot-template/...),
any http(s) URL whose path contains bot-template, and grokbot:// links.
"""

from __future__ import annotations

from urllib.parse import urlsplit

_TRAILING = "。，,.;；、)）]>\"'”’"


def clean_url(url: str) -> str:
    return url.strip().rstrip(_TRAILING)


def is_share_url(url: str) -> bool:
    raw = clean_url(url)
    if not raw or any(char in raw for char in ("\n", "\r", "\t", " ")):
        return False
    parts = urlsplit(raw)
    scheme = parts.scheme.lower()
    if scheme == "grokbot":
        return bool(parts.netloc or parts.path)
    if scheme not in {"http", "https"} or not parts.netloc:
        return False
    host = _host(parts.netloc)
    path = parts.path.lower()
    if host == "x.ai" and (path == "/bot" or path.startswith("/bot/") or path.startswith("/bot-template")):
        return True
    if "bot-template" in path or "bot-template" in host:
        return True
    return False


def share_kind_from_url(url: str) -> str:
    parts = urlsplit(clean_url(url))
    if "template" in f"{parts.netloc}{parts.path}".lower():
        return "template"
    return "skill"


def canonical_share_key(url: str) -> str:
    raw = clean_url(url)
    parts = urlsplit(raw)
    scheme = parts.scheme.lower()
    if scheme == "grokbot":
        path = parts.path.rstrip("/")
        return f"grokbot://{parts.netloc.lower()}{path}"
    path = parts.path.rstrip("/")
    return f"{scheme}://{_host(parts.netloc)}{path}"


def canonical_post_url(url: str) -> str:
    raw = url.strip()
    parts = urlsplit(raw)
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        return raw.casefold()
    host = _host(parts.netloc)
    if host == "twitter.com":
        host = "x.com"
    path = parts.path.rstrip("/")
    return f"{parts.scheme.lower()}://{host}{path}"


def extract_share_urls(text: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    lowered = text.lower()
    for marker in ("https://", "http://", "grokbot://"):
        start = 0
        while True:
            index = lowered.find(marker, start)
            if index < 0:
                break
            token = text[index:].split()[0]
            cleaned = clean_url(token)
            if is_share_url(cleaned):
                key = canonical_share_key(cleaned)
                if key not in seen:
                    seen.add(key)
                    found.append(cleaned)
            start = index + len(marker)
    return found


def choose_share_url(urls: list[str]) -> str:
    valid: list[str] = []
    seen: set[str] = set()
    for url in urls:
        cleaned = clean_url(url)
        if not is_share_url(cleaned):
            continue
        key = canonical_share_key(cleaned)
        if key in seen:
            continue
        seen.add(key)
        valid.append(cleaned)
    if not valid:
        return ""
    return sorted(valid, key=_share_sort_key)[0]


def safe_href(url: str, *, allow_grokbot: bool = False) -> str | None:
    raw = clean_url(url)
    if not raw or any(char in raw for char in ("\n", "\r", "\t", " ")):
        return None
    parts = urlsplit(raw)
    scheme = parts.scheme.lower()
    if scheme in {"http", "https"} and parts.netloc:
        return raw
    if allow_grokbot and scheme == "grokbot" and (parts.netloc or parts.path):
        return raw
    return None


def _share_sort_key(url: str) -> tuple:
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    host = _host(parts.netloc) if scheme in {"http", "https"} else ""
    if host == "x.ai" and scheme == "https":
        official = 0
    elif host == "x.ai":
        official = 1
    else:
        official = 2
    scheme_rank = 0 if scheme == "https" else 1 if scheme == "http" else 2
    return (official, scheme_rank, len(url), url)


def _host(netloc: str) -> str:
    host = netloc.lower()
    if host.startswith("www."):
        return host[4:]
    return host
