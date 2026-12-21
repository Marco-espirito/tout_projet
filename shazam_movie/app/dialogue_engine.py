"""Reconnaissance d'un film par son dialogue, sans bibliothèque locale.

Pipeline : audio -> transcription (Whisper local) -> identification du film.
Identification : LLM (Claude) si activé — reconnaît des dialogues quelconques —,
sinon repli sur Wikiquote/web (répliques cultes). Enrichissement TMDB optionnel.
"""

from pathlib import Path

from . import llm_lookup, lookup, tmdb
from .transcribe import candidate_queries, transcribe


def _llm_result(text: str, language: str | None) -> dict | None:
    """Identification via Claude, enrichie par TMDB. None si non concluant."""
    verdict = llm_lookup.identify_movie(text, language)
    if not verdict or not verdict.get("matched") or not verdict.get("title"):
        return None

    movie = None
    if tmdb.enabled():
        movie = tmdb.search_movie(verdict.get("original_title") or verdict["title"])

    return {
        "matched": True,
        "method": "llm",
        "title": (movie or {}).get("title") or verdict["title"],
        "year": (movie or {}).get("year") or verdict.get("year"),
        "overview": (movie or {}).get("overview") or verdict.get("reason"),
        "poster_url": (movie or {}).get("poster_url"),
        "source": "claude",
        "confidence": verdict.get("confidence"),
        "candidates": [{"title": verdict["title"], "year": verdict.get("year"), "source": "claude"}],
        "transcript": text,
        "language": language,
        "tmdb_used": tmdb.enabled(),
    }


def _free_result(transcription: dict) -> dict:
    """Identification via Wikiquote/web (répliques cultes), enrichie par TMDB."""
    text = transcription["text"]

    # Essaie les répliques les plus distinctives jusqu'à trouver des candidats.
    query = ""
    raw_candidates: list[dict] = []
    for candidate_query in candidate_queries(transcription, n=3):
        found = lookup.find_candidates(candidate_query)
        if found:
            query, raw_candidates = candidate_query, found
            break
        query = query or candidate_query

    if not raw_candidates:
        return {
            "matched": False,
            "reason": "Réplique transcrite mais aucun film trouvé. "
            "Essaie un extrait avec une réplique plus marquante "
            "(ou active l'identification par IA).",
            "transcript": text,
            "query": query,
            "language": transcription.get("language"),
        }

    # Enrichissement TMDB : valide et complète chaque candidat, classe par popularité.
    enriched = []
    if tmdb.enabled():
        for cand in raw_candidates:
            movie = tmdb.search_movie(cand["title"])
            if movie:
                movie["source"] = cand["source"]
                enriched.append(movie)
        enriched.sort(key=lambda m: m.get("popularity", 0), reverse=True)

    candidates = enriched or [
        {"title": c["title"], "source": c["source"]} for c in raw_candidates
    ]
    best = candidates[0]

    return {
        "matched": True,
        "method": "quote",
        "title": best.get("title"),
        "year": best.get("year"),
        "overview": best.get("overview"),
        "poster_url": best.get("poster_url"),
        "source": best.get("source"),
        "candidates": candidates[:5],
        "transcript": text,
        "query": query,
        "language": transcription.get("language"),
        "tmdb_used": tmdb.enabled(),
    }


def recognize_by_dialogue(clip: Path) -> dict:
    transcription = transcribe(clip)
    text = transcription["text"]
    language = transcription.get("language")
    if not text:
        return {
            "matched": False,
            "reason": "Aucun dialogue audible dans l'extrait.",
            "transcript": "",
            "language": language,
        }

    # 1) LLM d'abord s'il est activé (large couverture).
    if llm_lookup.enabled():
        llm = _llm_result(text, language)
        if llm:
            return llm

    # 2) Repli sur la recherche gratuite (répliques cultes).
    return _free_result(transcription)
