"""Word-window document chunker preserving source filename and page/section metadata."""

from __future__ import annotations

from dataclasses import dataclass

from llm.doc_loader import ExtractedSegment


@dataclass
class DocumentChunk:
    chunk_id: str
    document_id: int
    source_filename: str
    location_label: str
    chunk_index: int
    text: str


def chunk_segments(
    segments: list[ExtractedSegment],
    *,
    document_id: int,
    chunk_size_words: int = 400,
    overlap_words: int = 60,
) -> list[DocumentChunk]:
    """Split extracted segments into overlapping word chunks."""
    if chunk_size_words <= 0:
        raise ValueError("chunk_size_words must be positive.")
    step = max(1, chunk_size_words - max(0, overlap_words))

    chunks: list[DocumentChunk] = []
    chunk_idx = 0
    for seg in segments:
        words = seg.text.split()
        if not words:
            continue
        start = 0
        while start < len(words):
            window = words[start : start + chunk_size_words]
            chunks.append(
                DocumentChunk(
                    chunk_id=f"doc{document_id}_c{chunk_idx}",
                    document_id=document_id,
                    source_filename=seg.source_filename,
                    location_label=seg.location_label,
                    chunk_index=chunk_idx,
                    text=" ".join(window),
                )
            )
            chunk_idx += 1
            if start + chunk_size_words >= len(words):
                break
            start += step
    return chunks
