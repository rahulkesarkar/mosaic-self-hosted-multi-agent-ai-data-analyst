"""Deterministic, bounded, overlapping text chunking."""

from __future__ import annotations

CHUNKING_VERSION = "char-window-v1-1600-160"
DEFAULT_MAX_CHARS = 1600
DEFAULT_OVERLAP_CHARS = 160


def chunk_text(
    content: str,
    max_chars: int = DEFAULT_MAX_CHARS,
    overlap_chars: int = DEFAULT_OVERLAP_CHARS,
) -> tuple[str, ...]:
    """Split text into deterministic bounded chunks with controlled overlap."""

    if not isinstance(content, str):
        raise TypeError("content must be a string.")

    if max_chars < 1:
        raise ValueError("max_chars must be positive.")

    if overlap_chars < 0 or overlap_chars >= max_chars:
        raise ValueError("overlap_chars must be non-negative and smaller than max_chars.")

    text = content.replace("\r\n", "\n").replace("\r", "\n").strip()

    if not text:
        return ()

    chunks: list[str] = []
    start = 0
    length = len(text)

    while start < length:
        hard_end = min(start + max_chars, length)
        end = hard_end

        if hard_end < length:
            minimum_boundary = start + int(max_chars * 0.65)
            candidates = []

            for separator in ("\n\n", "\n", ". ", "; ", " "):
                position = text.rfind(
                    separator, minimum_boundary, hard_end
                )
                if position >= 0:
                    candidates.append(position + len(separator))

            if candidates:
                end = max(candidates)

        piece = text[start:end].strip()

        if piece:
            if len(piece) > max_chars:
                raise RuntimeError("Chunk length invariant violated.")
            chunks.append(piece)

        if end >= length:
            break

        next_start = max(start + 1, end - overlap_chars)

        while next_start < length and text[next_start].isspace():
            next_start += 1

        if next_start <= start:
            raise RuntimeError("Chunking failed to advance.")

        start = next_start

    return tuple(chunks)
