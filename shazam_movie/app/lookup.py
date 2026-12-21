"""Retrouve des titres de films candidats à partir d'une réplique.

OpenSubtitles ne cherche pas dans le texte des dialogues : on passe donc par
Wikiquote (précis, sans clé) puis par une recherche web de secours (DuckDuckGo).
Les candidats sont ensuite validés/enrichis via TMDB (voir dialogue_engine).
"""

import html
import re

import httpx

# Wikimedia impose un User-Agent descriptif avec un contact, sinon 403.
WIKI_UA = (
    "ShazamMovieMVP/0.2 (https://github.com/local/shazam-movie; "
    "educational project) httpx"
)
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
TIMEOUT = httpx.Timeout(12.0)


def _clean_title(title: str) -> str:
    # Retire les parenthèses de désambiguïsation : "Titre (film)" -> "Titre".
    title = html.unescape(title)
    return re.sub(r"\s*\([^)]*\)\s*$", "", title).strip()


def search_wikiquote(phrase: str, langs=("fr", "en")) -> list[dict]:
    """Cherche la réplique sur Wikiquote ; les titres de page ~ œuvres sources."""
    candidates: list[dict] = []
    seen = set()
    for lang in langs:
        try:
            resp = httpx.get(
                f"https://{lang}.wikiquote.org/w/api.php",
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": f'"{phrase}"',
                    "srlimit": 5,
                    "format": "json",
                },
                headers={"User-Agent": WIKI_UA},
                timeout=TIMEOUT,
            )
            resp.raise_for_status()
            for hit in resp.json().get("query", {}).get("search", []):
                title = _clean_title(hit["title"])
                key = title.lower()
                if title and key not in seen:
                    seen.add(key)
                    candidates.append({"title": title, "source": f"wikiquote:{lang}"})
        except (httpx.HTTPError, ValueError):
            continue
    return candidates


def search_duckduckgo(phrase: str) -> list[dict]:
    """Recherche web de secours : extrait les titres de résultats."""
    try:
        resp = httpx.get(
            "https://html.duckduckgo.com/html/",
            params={"q": f'"{phrase}" film'},
            headers={"User-Agent": BROWSER_UA},
            timeout=TIMEOUT,
            follow_redirects=True,
        )
        resp.raise_for_status()
    except httpx.HTTPError:
        return []

    raw_titles = re.findall(r'class="result__a"[^>]*>(.*?)</a>', resp.text, re.S)
    candidates: list[dict] = []
    seen = set()
    for raw in raw_titles[:6]:
        text = html.unescape(re.sub(r"<[^>]+>", "", raw)).strip()
        key = text.lower()
        if text and key not in seen:
            seen.add(key)
            candidates.append({"title": text, "source": "duckduckgo"})
    return candidates


def find_candidates(phrase: str) -> list[dict]:
    """Wikiquote (précis) complété par DuckDuckGo, dédupliqué."""
    phrase = (phrase or "").strip()
    if len(phrase) < 4:
        return []
    candidates = search_wikiquote(phrase)
    seen = {c["title"].lower() for c in candidates}
    for cand in search_duckduckgo(phrase):
        if cand["title"].lower() not in seen:
            candidates.append(cand)
    return candidates
