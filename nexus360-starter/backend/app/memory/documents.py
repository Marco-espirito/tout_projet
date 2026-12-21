"""Bounded human text import; never opens a client-supplied path."""
import hashlib
import re
from fastapi import HTTPException

MAX_BYTES = 48000
MAX_CHARACTERS = 12000


def validated_document(filename: str, content: str) -> tuple[str, str, str]:
    if (not 1 <= len(filename) <= 120 or filename != filename.strip()
            or filename.startswith('.') or re.search(r'[\\/:<>"|?*\x00-\x1f\x7f]', filename)
            or not filename.casefold().endswith(('.txt', '.md'))):
        raise HTTPException(422, 'A plain .txt or .md filename is required')
    try:
        filename.encode('utf-8')
        if len(content.encode('utf-8')) > MAX_BYTES:
            raise HTTPException(422, 'Document byte budget exceeded')
    except UnicodeEncodeError:
        raise HTTPException(422, 'Valid Unicode text is required') from None
    text = content.removeprefix('\ufeff').replace('\r\n', '\n').replace('\r', '\n').strip()
    if (not 1 <= len(text) <= MAX_CHARACTERS
            or any(ord(char) < 32 and char not in '\n\t' or ord(char) == 127 for char in text)):
        raise HTTPException(422, 'A nonempty plain text document within the budget is required')
    try:
        encoded = text.encode('utf-8')
    except UnicodeEncodeError:
        raise HTTPException(422, 'Valid Unicode text is required') from None
    if len(encoded) > MAX_BYTES:
        raise HTTPException(422, 'Document byte budget exceeded')
    return filename, text, hashlib.sha256(encoded).hexdigest()
