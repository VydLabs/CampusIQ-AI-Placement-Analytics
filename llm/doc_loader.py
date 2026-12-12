"""Validated PDF and DOCX text extraction preserving page/section provenance."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ALLOWED_EXTENSIONS = {".pdf", ".docx"}


@dataclass
class ExtractedSegment:
    source_filename: str
    location_label: str  # e.g. "Page 2" or "Section 4"
    text: str


def extract_document_segments(
    file_path: Path,
    max_bytes: int,
    source_filename: str | None = None,
) -> list[ExtractedSegment]:
    """Validate file type/size and extract text with honest page or section labels."""
    if not file_path.exists():
        raise FileNotFoundError(f"Uploaded file not found: {file_path}")
    ext = file_path.suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file extension '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}")
    size_bytes = file_path.stat().st_size
    if size_bytes == 0:
        raise ValueError("Uploaded file is empty.")
    if size_bytes > max_bytes:
        raise ValueError(f"File exceeds maximum size limit ({max_bytes // (1024 * 1024)} MB).")

    filename = source_filename or file_path.name
    if ext == ".pdf":
        return _extract_pdf(file_path, filename)
    return _extract_docx(file_path, filename)


def _extract_pdf(file_path: Path, filename: str) -> list[ExtractedSegment]:
    import pymupdf

    segments: list[ExtractedSegment] = []
    with pymupdf.open(file_path) as doc:
        for page_idx, page in enumerate(doc, start=1):
            text = (page.get_text("text") or "").strip()
            if text:
                segments.append(
                    ExtractedSegment(
                        source_filename=filename,
                        location_label=f"Page {page_idx}",
                        text=text,
                    )
                )
    if not segments:
        raise ValueError(f"No extractable text found in PDF '{filename}'.")
    return segments


def _extract_docx(file_path: Path, filename: str) -> list[ExtractedSegment]:
    from docx import Document

    doc = Document(str(file_path))
    segments: list[ExtractedSegment] = []
    current_heading = "Section 1"
    section_num = 1
    buffer: list[str] = []

    for para in doc.paragraphs:
        txt = (para.text or "").strip()
        if not txt:
            continue
        style_name = (para.style.name if para.style else "").lower()
        if "heading" in style_name:
            if buffer:
                segments.append(
                    ExtractedSegment(
                        source_filename=filename,
                        location_label=current_heading,
                        text="\n".join(buffer),
                    )
                )
                buffer = []
                section_num += 1
            current_heading = f"Section {section_num}: {txt[:60]}"
        else:
            buffer.append(txt)

    # Also capture tables so policy criteria tables are searchable
    for t_idx, table in enumerate(doc.tables, start=1):
        rows_txt = []
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                rows_txt.append(" | ".join(cells))
        if rows_txt:
            segments.append(
                ExtractedSegment(
                    source_filename=filename,
                    location_label=f"Table {t_idx}",
                    text="\n".join(rows_txt),
                )
            )

    if buffer:
        segments.append(
            ExtractedSegment(
                source_filename=filename,
                location_label=current_heading,
                text="\n".join(buffer),
            )
        )

    if not segments:
        raise ValueError(f"No extractable text found in DOCX '{filename}'.")
    return segments
