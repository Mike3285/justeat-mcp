"""Accent-insensitive prefix matching for catalog searches."""
import re
import unicodedata


def normalize(text: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKD', text.casefold()) if not unicodedata.combining(c))


def matches(query: str, *fields: str) -> bool:
    # Prefix matching also handles pizza/pizzeria without language-specific rules.
    words = re.findall(r'\w+', normalize(' '.join(fields)))
    return all(any(w.startswith(q) for w in words) for q in re.findall(r'\w+', normalize(query)))

