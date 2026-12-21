"""Téléchargement de l'audio d'un lien (TikTok, YouTube, Instagram…) via yt-dlp.

On récupère un flux audio brut (m4a/webm/mp4) que faster-whisper décode ensuite
avec PyAV : aucun ffmpeg requis, donc pas de post-traitement.
"""

import tempfile
from pathlib import Path
from urllib.parse import urlparse

# Garde-fou : taille max téléchargée (octets) pour éviter les très longues vidéos.
MAX_FILESIZE = 60 * 1024 * 1024


class DownloadError(ValueError):
    pass


def _valid_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def download_media(url: str) -> Path:
    """Télécharge l'audio du lien dans un dossier temporaire, renvoie le chemin.

    L'appelant est responsable de supprimer le fichier (et son dossier parent).
    """
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import DownloadError as YTDownloadError

    url = (url or "").strip()
    if not _valid_url(url):
        raise DownloadError("Lien invalide : fournis une URL http(s).")

    tmp_dir = Path(tempfile.mkdtemp(prefix="shazam_url_"))
    options = {
        "format": "bestaudio/best",
        "outtmpl": str(tmp_dir / "media.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": 20,
        "max_filesize": MAX_FILESIZE,
        "restrictfilenames": True,
        "retries": 2,
    }

    try:
        with YoutubeDL(options) as ydl:
            ydl.extract_info(url, download=True)
    except YTDownloadError as error:
        raise DownloadError(f"Téléchargement impossible : {error}") from error

    files = [p for p in tmp_dir.iterdir() if p.is_file()]
    if not files:
        raise DownloadError(
            "Aucun média téléchargé (lien privé, supprimé, ou trop volumineux ?)."
        )
    return max(files, key=lambda p: p.stat().st_size)
