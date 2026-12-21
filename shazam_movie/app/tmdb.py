"""Enrichissement optionnel via TMDB (affiche, année, synopsis).

Actif seulement si la variable d'environnement TMDB_API_KEY est définie
(clé v3 gratuite : https://www.themoviedb.org/settings/api).
"""

import os

import httpx

API_KEY = os.environ.get("TMDB_API_KEY")
IMG_BASE = "https://image.tmdb.org/t/p/w342"
TIMEOUT = httpx.Timeout(10.0)


def enabled() -> bool:
    return bool(API_KEY)


def search_movie(title: str) -> dict | None:
    """Retourne le meilleur film TMDB pour un titre, ou None."""
    if not API_KEY or not title:
        return None
    try:
        resp = httpx.get(
            "https://api.themoviedb.org/3/search/movie",
            params={"api_key": API_KEY, "query": title, "include_adult": "false"},
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
        results = resp.json().get("results") or []
    except (httpx.HTTPError, ValueError):
        return None
    if not results:
        return None

    # TMDB trie déjà par pertinence ; on prend le premier.
    movie = results[0]
    poster = movie.get("poster_path")
    release = movie.get("release_date") or ""
    return {
        "tmdb_id": movie.get("id"),
        "title": movie.get("title"),
        "original_title": movie.get("original_title"),
        "year": release[:4] or None,
        "overview": movie.get("overview") or None,
        "poster_url": f"{IMG_BASE}{poster}" if poster else None,
        "popularity": movie.get("popularity", 0),
    }
