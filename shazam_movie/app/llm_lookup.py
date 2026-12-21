"""Identification du film via un LLM (Claude) à partir de la transcription.

Optionnel : actif seulement si ANTHROPIC_API_KEY est défini. Contrairement à la
recherche Wikiquote/web (limitée aux répliques cultes), le LLM s'appuie sur sa
connaissance du cinéma et reconnaît des dialogues quelconques de films connus.
"""

import json
import os
import re

MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-opus-4-8")

SYSTEM = (
    "Tu es un expert du cinéma et des séries. On te donne la transcription de "
    "l'audio d'un court extrait (dialogue, souvent en français, parfois doublé). "
    "Identifie le film ou la série d'où provient ce dialogue.\n"
    "Réponds UNIQUEMENT par un objet JSON, sans texte autour, au format :\n"
    '{"matched": bool, "title": str|null, "original_title": str|null, '
    '"year": int|null, "type": "film"|"série"|null, "confidence": number, '
    '"reason": str}\n'
    "Règles : n'invente jamais. Si tu n'es pas raisonnablement sûr, mets "
    '"matched": false et "confidence" bas. "confidence" va de 0 à 1. '
    '"reason" explique brièvement (réplique reconnue, indices).'
)


def enabled() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def _extract_json(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except ValueError:
        return None


def identify_movie(transcript: str, language: str | None = None) -> dict | None:
    """Interroge Claude pour identifier le film. None si erreur ou vide."""
    if not enabled() or not transcript.strip():
        return None

    import anthropic

    prompt = (
        f"Langue détectée : {language or 'inconnue'}.\n"
        f"Transcription de l'extrait :\n\"\"\"\n{transcript.strip()}\n\"\"\""
    )
    try:
        client = anthropic.Anthropic()
        response = client.with_options(timeout=30.0).messages.create(
            model=MODEL,
            max_tokens=400,
            system=SYSTEM,
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.APIError:
        return None

    text = next((b.text for b in response.content if b.type == "text"), "")
    return _extract_json(text)
