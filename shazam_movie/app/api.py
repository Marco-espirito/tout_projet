import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .dialogue_engine import recognize_by_dialogue
from .download import DownloadError, download_media
from .engine import MovieRecognizer
from . import llm_lookup, tmdb


app = FastAPI(title="Shazam Movie", version="0.2.0")

# Autorise le frontend React (Vite) à appeler l'API depuis n'importe quel port local.
# En dev, le proxy Vite (/api) rend le CORS inutile ; ceci couvre le cas où l'app
# compilée est servie séparément.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_methods=["*"],
    allow_headers=["*"],
)

recognizer = MovieRecognizer()


@contextmanager
def saved_upload(file: UploadFile):
    """Écrit l'upload dans un fichier temporaire, nettoyé à la sortie."""
    suffix = Path(file.filename or "clip.mp4").suffix or ".mp4"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temporary:
        path = Path(temporary.name)
        shutil.copyfileobj(file.file, temporary)
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)


@app.get("/health")
def health():
    return {"status": "ok", "tmdb": tmdb.enabled(), "llm": llm_lookup.enabled()}


@app.post("/recognize")
def recognize(file: UploadFile = File(...)):
    """Reconnaissance par empreinte visuelle (collection locale de référence)."""
    with saved_upload(file) as path:
        try:
            return recognizer.recognize(path)
        except (ValueError, FileNotFoundError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/recognize/dialogue")
def recognize_dialogue(file: UploadFile = File(...)):
    """Reconnaissance par dialogue : transcription locale + recherche du film."""
    with saved_upload(file) as path:
        try:
            return recognize_by_dialogue(path)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error


class UrlRequest(BaseModel):
    url: str


@app.post("/recognize/url")
def recognize_url(body: UrlRequest):
    """Reconnaissance par dialogue à partir d'un lien (TikTok, YouTube…)."""
    try:
        media = download_media(body.url)
    except DownloadError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    tmp_dir = media.parent
    try:
        result = recognize_by_dialogue(media)
        result["source_url"] = body.url
        return result
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
