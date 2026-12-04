"""Tokenisation shared by BM25, the hashing embedder and the mock LLM."""

from __future__ import annotations

import re

STOPWORDS = frozenset(
    (
        "a an and are as at be been by can do does for from has have how i if in into is it its me "
        "my of on or our should so than that the their then there these this to was we what when "
        "where which while who why will with you your after before during about over under up down "
        "out not no any all more most must may might would could also just only very"
    ).split()
)

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[._][a-z0-9]+)*")


def tokenize(text: str, *, drop_stopwords: bool = True) -> list[str]:
    tokens = _TOKEN_RE.findall(text.lower())
    if drop_stopwords:
        tokens = [t for t in tokens if t not in STOPWORDS]
    return tokens


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
