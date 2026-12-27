"""
Question Normalizer for English, Tamil Unicode, and Mathematical Expressions.
Preserves original question_text untouched; produces separate normalized_text,
content tokens, numeric signatures, and deterministic hashes.
"""
import hashlib
import re
import unicodedata
from typing import List, Set

# Common English + academic boilerplate stopwords (never merged on generic words alone)
STOPWORDS: Set[str] = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "by", "at", "from",
    "is", "are", "was", "were", "be", "been", "being", "as", "that", "this", "these", "those",
    "it", "its", "which", "who", "whom", "whose", "what", "when", "where", "why", "how",
    "following", "given", "below", "above", "choose", "correct", "appropriate", "most",
    "suitable", "answer", "question", "questions", "write", "explain", "state", "define",
    "briefly", "detail", "any", "two", "three", "four", "one", "each", "between", "into",
    "about", "underlined", "word", "words", "sentence", "sentences", "blank", "blanks",
    "option", "options", "find", "value", "values", "called", "known", "refers",
}

# Stem-equivalence normalization (only canonicalizes leading directive verbs)
LEADING_DIRECTIVE_PATTERNS = [
    (re.compile(r"^\s*(?:what\s+is\s+meant\s+by|what\s+do\s+you\s+mean\s+by|define)\s+", re.IGNORECASE), "define "),
    (re.compile(r"^\s*(?:distinguish\s+between|differentiate\s+between|write\s+the\s+differences?\s+between)\s+", re.IGNORECASE), "differentiate "),
    (re.compile(r"^\s*(?:state\s+and\s+explain|explain\s+in\s+detail|explain\s+briefly|briefly\s+explain)\s+", re.IGNORECASE), "explain "),
    (re.compile(r"^\s*(?:list\s+out|enumerate|write\s+any\s+\w+)\s+", re.IGNORECASE), "list "),
]

_UNICODE_TOKEN_RE = re.compile(r"[A-Za-z0-9\u0B80-\u0BFF]{2,}")
_NUMERIC_TOKEN_RE = re.compile(r"\b\d+(?:\.\d+)?\b")


def normalize_math_expressions(text: str) -> str:
    """Standardize mathematical operators and spacing without destroying expressions."""
    t = text
    t = t.replace("×", "*").replace("÷", "/").replace("−", "-").replace("–", "-").replace("—", "-")
    t = t.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    # Standardize spacing around =, +, *, /
    t = re.sub(r"\s*([=+\-*/])\s*", r" \1 ", t)
    return t


def normalize_question(raw_text: str) -> str:
    """
    Normalize English, Tamil Unicode, and Math expressions while preserving
    Tamil (\u0B80-\u0BFF) characters intact and never mutating the original text.
    """
    if not raw_text:
        return ""
    t = unicodedata.normalize("NFC", raw_text).strip()
    # Remove leading question numbering ("1.", "14)", "(i)")
    t = re.sub(r"^\s*(?:\(?\d{1,2}\)?[\.\):]|\([ivx]+\))\s*", "", t, flags=re.IGNORECASE)
    # Remove leading numeric artifact prefixes leaked from bilingual Tamil options if any
    t = normalize_math_expressions(t)
    t = t.lower()
    for pat, repl in LEADING_DIRECTIVE_PATTERNS:
        t = pat.sub(repl, t)
    # Remove punctuation except math operators, Tamil characters, alphanumerics, and spaces
    t = re.sub(r"[^a-z0-9\u0B80-\u0BFF+\-*/=^(){}\[\]\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def normalized_hash(normalized_text: str) -> str:
    return hashlib.sha256(normalized_text.encode("utf-8")).hexdigest()[:24]


def extract_content_tokens(normalized_text: str) -> Set[str]:
    """Extract distinctive English, Tamil, and numeric tokens excluding generic stopwords."""
    return {
        tok
        for tok in _UNICODE_TOKEN_RE.findall(normalized_text)
        if tok not in STOPWORDS and len(tok) >= 2
    }


def extract_numeric_signature(text: str) -> List[str]:
    """Extract sorted numeric literals to prevent merging mathematically distinct numerical problems."""
    return sorted(_NUMERIC_TOKEN_RE.findall(text or ""))
