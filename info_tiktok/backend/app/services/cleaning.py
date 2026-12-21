import hashlib
import json
import re
import unicodedata

from bs4 import BeautifulSoup
from langdetect import DetectorFactory, detect_langs
from langdetect.lang_detect_exception import LangDetectException


def clean_article(content: str | None) -> str:
    soup = BeautifulSoup(content or "", "html.parser")
    for element in soup.select("script, style, nav, footer, aside, form, noscript"):
        element.decompose()
    text = unicodedata.normalize("NFKC", soup.get_text(" ", strip=True))
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b\ufeff]", "", text)
    return " ".join(text.split())


def article_hash(title: str, source_id: int, url: str) -> str:
    normalized_title = clean_article(title).casefold()
    payload = json.dumps([normalized_title, source_id, url], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def detect_language(text: str, fallback: str = "und") -> str:
    if len(text) < 80:
        return fallback
    DetectorFactory.seed = 0
    try:
        predictions = detect_langs(text[:10000])
        return predictions[0].lang if predictions[0].prob >= 0.9 else fallback
    except LangDetectException:
        return fallback
