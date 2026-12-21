"""Deterministic lexical excerpts with exact Unicode character offsets."""
import re
from typing import TypedDict

WORDS = re.compile(r'[^\W_]{2,}')
PASSAGE_LIMIT = 350
CORE_LIMIT = 250


class Passage(TypedDict):
    excerpt: str
    excerpt_start: int
    excerpt_end: int
    excerpt_total_chars: int
    excerpt_version: str


def search_terms(query: str) -> list[str]:
    # Keep the existing eight-word admission budget, including repeated words.
    return list(dict.fromkeys(WORDS.findall(query.casefold())[:8]))


def extract_passage(content: str, query: str = '') -> Passage:
    terms = set(search_terms(query))
    hits = [(match.start(), match.end(), match.group().casefold())
        for match in WORDS.finditer(content) if match.group().casefold() in terms]
    # Linear sliding window: favor distinct query words, then bounded frequency,
    # then earliest position. Repeated boilerplate cannot outscore more coverage.
    left = 0
    counts: dict[str, int] = {}
    best_score = (0, 0, 0)
    anchor = 0
    for right, (start, end, word) in enumerate(hits):
        counts[word] = counts.get(word, 0) + 1
        while left < right and end - hits[left][0] > CORE_LIMIT:
            old_word = hits[left][2]
            counts[old_word] -= 1
            if counts[old_word] == 0:
                del counts[old_word]
            left += 1
        score = (len(counts), min(right - left + 1, 8), -hits[left][0])
        if score > best_score:
            best_score, anchor = score, hits[left][0]
    start = min(max(0, anchor - 80), max(0, len(content) - PASSAGE_LIMIT))
    end = min(len(content), start + PASSAGE_LIMIT)
    return {'excerpt': content[start:end], 'excerpt_start': start, 'excerpt_end': end,
        'excerpt_total_chars': len(content), 'excerpt_version': 'lexical-window-v1'}
