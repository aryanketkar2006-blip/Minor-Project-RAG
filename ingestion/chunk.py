"""Pack lines into ~220-word chunks with overlap (the embedding model reads ~512 tokens)."""

MAX_WORDS = 220
OVERLAP_WORDS = 40


def chunk(text: str, max_words: int = MAX_WORDS, overlap: int = OVERLAP_WORDS) -> list[str]:
    if not 0 <= overlap < max_words:
        raise ValueError("overlap must be smaller than max_words")

    # Split into lines, hard-splitting any line that is too long on its own.
    pieces: list[list[str]] = []
    step = max_words - overlap
    for line in text.split("\n"):
        words = line.split()
        for start in range(0, len(words), step):
            pieces.append(words[start : start + step])

    chunks: list[str] = []
    lines: list[list[str]] = []
    size = fresh = 0
    for words in pieces:
        if size + len(words) > max_words and fresh:
            chunks.append("\n".join(" ".join(l) for l in lines))
            tail = [w for l in lines for w in l][-overlap:] if overlap else []
            lines, size, fresh = ([tail] if tail else []), len(tail), 0
        lines.append(words)
        size += len(words)
        fresh += len(words)
    if fresh:
        chunks.append("\n".join(" ".join(l) for l in lines))
    return chunks
