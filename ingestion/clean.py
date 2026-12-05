import re
import unicodedata


def clean(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("\x00", "")
    text = re.sub(r"(\w)-\n(?=[a-z])", r"\1", text)     # re-join hyphenated words
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def mostly_english(text: str) -> bool:
    """False for Hindi or garbled text, which the English-only model cannot search."""
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and sum(c.isascii() for c in letters) / len(letters) >= 0.7
