"""Transcription audio locale via faster-whisper (aucun service externe)."""

import os
from pathlib import Path

# Modèle Whisper : "tiny"/"base"/"small"/"medium". "small" = bon compromis
# précision/vitesse sur CPU pour du dialogue. Surchargeable via WHISPER_MODEL.
MODEL_SIZE = os.environ.get("WHISPER_MODEL", "small")

_model = None


def _get_model():
    """Charge le modèle une seule fois (coûteux)."""
    global _model
    if _model is None:
        from faster_whisper import WhisperModel

        _model = WhisperModel(MODEL_SIZE, device="cpu", compute_type="int8")
    return _model


def transcribe(path: Path) -> dict:
    """Transcrit la bande-son d'un fichier média.

    Retourne {language, text, segments:[{start, end, text}]}.
    faster-whisper décode l'audio via PyAV : pas besoin de ffmpeg installé.
    """
    model = _get_model()
    try:
        segments_iter, info = model.transcribe(str(path), vad_filter=True)
    except Exception:
        # Le filtre VAD (onnxruntime) peut échouer selon l'environnement : on réessaie sans.
        segments_iter, info = model.transcribe(str(path), vad_filter=False)

    segments = [
        {"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()}
        for s in segments_iter
        if s.text and s.text.strip()
    ]
    text = " ".join(s["text"] for s in segments).strip()
    return {
        "language": getattr(info, "language", None),
        "text": text,
        "segments": segments,
    }


def candidate_queries(transcription: dict, n: int = 3) -> list[str]:
    """Répliques les plus distinctives (les plus longues) à tester, dédupliquées."""
    segments = transcription.get("segments") or []
    if not segments:
        text = transcription.get("text", "").strip()
        return [text] if text else []
    ordered = sorted(segments, key=lambda s: len(s["text"]), reverse=True)
    queries: list[str] = []
    for seg in ordered:
        text = seg["text"].strip()
        if len(text) >= 12 and text not in queries:
            queries.append(text)
        if len(queries) >= n:
            break
    return queries


def best_query(transcription: dict) -> str:
    """Réplique la plus distinctive (compat. rétro)."""
    queries = candidate_queries(transcription, n=1)
    return queries[0] if queries else transcription.get("text", "").strip()
