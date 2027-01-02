"""Keyword matching for English and Khmer."""
import re

KHMER = re.compile(r"[\u1780-\u17ff]")


def found(text: str, keyword: str) -> bool:
    if KHMER.search(keyword):
        return keyword in text  # no word spaces in Khmer
    flags = 0 if keyword.isupper() and len(keyword) <= 3 else re.IGNORECASE
    return re.search(rf"(?<![A-Za-z0-9_]){re.escape(keyword)}s?(?![A-Za-z0-9_])", text, flags) is not None


def first_match(text: str, words: dict | list) -> str | None:
    """words is a list, or {"en": [...], "km": [...]}."""
    if isinstance(words, dict):
        words = words.get("en", []) + words.get("km", [])
    return next((w for w in words if found(text, w)), None)
