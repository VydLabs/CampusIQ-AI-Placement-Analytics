"""Retrieval-Augmented Generation (RAG) service for institutional placement documents."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from backend.config import settings
from database.models import RagDocument
from llm.chunker import chunk_segments
from llm.client import HuggingFaceLLMService, get_llm_service
from llm.doc_loader import extract_document_segments
from search_engine.embedder import TextEmbedder, get_default_embedder


class InstitutionalRAGService:
    """Handles PDF/DOCX ingestion, FAISS indexing, retrieval, and grounded LLM answers."""

    def __init__(
        self,
        *,
        upload_dir: Path | None = None,
        index_dir: Path | None = None,
        embedder: TextEmbedder | None = None,
        llm_service: HuggingFaceLLMService | None = None,
    ) -> None:
        self.upload_dir = upload_dir or settings.UPLOAD_DIR
        self.index_dir = index_dir or settings.FAISS_INDEX_DIR
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.index_dir / "rag_docs.index"
        self.meta_path = self.index_dir / "rag_docs_meta.json"
        self.embedder = embedder or get_default_embedder()
        self.llm_service = llm_service or get_llm_service()

    def ingest_bytes(
        self,
        db: Session,
        *,
        filename: str,
        content: bytes,
        category: str = "Placement Policy",
        uploaded_by_user_id: int | None = None,
    ) -> RagDocument:
        """Validate, save, extract, chunk, embed, and index an uploaded PDF or DOCX."""
        safe_name = Path(filename).name
        if not safe_name:
            raise ValueError("Invalid filename.")
        if len(content) == 0:
            raise ValueError("Uploaded file is empty.")
        if len(content) > settings.max_upload_bytes:
            raise ValueError(f"File exceeds {settings.MAX_UPLOAD_MB} MB upload limit.")

        unique_prefix = uuid.uuid4().hex[:8]
        saved_path = self.upload_dir / f"{unique_prefix}_{safe_name}"
        saved_path.write_bytes(content)

        try:
            segments = extract_document_segments(
                saved_path,
                max_bytes=settings.max_upload_bytes,
                source_filename=safe_name,
            )
        except Exception:
            if saved_path.exists():
                saved_path.unlink()
            raise

        import faiss

        doc_record = RagDocument(
            filename=safe_name,
            category=category,
            file_path=str(saved_path),
            file_size_bytes=len(content),
            chunk_count=0,
            uploaded_by_user_id=uploaded_by_user_id,
        )
        db.add(doc_record)
        db.flush()

        chunks = chunk_segments(
            segments,
            document_id=doc_record.id,
            chunk_size_words=settings.CHUNK_SIZE_WORDS,
            overlap_words=settings.CHUNK_OVERLAP_WORDS,
        )
        doc_record.chunk_count = len(chunks)

        texts = [c.text for c in chunks]
        vectors = self.embedder.encode(texts)
        dim = vectors.shape[1]

        existing_meta: list[dict[str, Any]] = []
        if self.index_path.exists() and self.meta_path.exists():
            index = faiss.read_index(str(self.index_path))
            existing_meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
        else:
            index = faiss.IndexFlatIP(dim)

        index.add(vectors)
        for c in chunks:
            existing_meta.append(
                {
                    "chunk_id": c.chunk_id,
                    "document_id": c.document_id,
                    "source_filename": c.source_filename,
                    "location_label": c.location_label,
                    "chunk_index": c.chunk_index,
                    "text": c.text,
                }
            )

        faiss.write_index(index, str(self.index_path))
        self.meta_path.write_text(json.dumps(existing_meta, indent=2), encoding="utf-8")
        db.commit()
        db.refresh(doc_record)
        return doc_record

    def list_documents(self, db: Session) -> list[RagDocument]:
        return db.query(RagDocument).order_by(RagDocument.id.desc()).all()

    def retrieve(self, query: str, top_k: int | None = None, min_score: float = 0.15) -> list[dict[str, Any]]:
        """Retrieve relevant document chunks with filename and page/section metadata."""
        if not query.strip() or not self.index_path.exists() or not self.meta_path.exists():
            return []
        meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
        if not meta:
            return []

        import faiss

        index = faiss.read_index(str(self.index_path))
        if index.ntotal == 0:
            return []

        k = min(top_k or settings.RAG_TOP_K, index.ntotal)
        q_vec = self.embedder.encode([query.strip()])
        scores, indices = index.search(q_vec, k)

        hits: list[dict[str, Any]] = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0 or idx >= len(meta):
                continue
            if float(score) < min_score:
                continue
            item = dict(meta[idx])
            item["score"] = round(float(score), 4)
            hits.append(item)
        return hits

    def answer_question(self, question: str, top_k: int | None = None) -> dict[str, Any]:
        """Retrieve institutional passages and generate a strictly grounded LLM answer."""
        chunks = self.retrieve(question, top_k=top_k)
        if not chunks:
            return {
                "answer": (
                    "The requested information was not found in the indexed institutional placement documents. "
                    "Please upload the relevant policy or guideline document first."
                ),
                "grounded": False,
                "sources": [],
                "retrieved_chunks": [],
            }

        context_blocks = [
            f"[Source {i}: {c['source_filename']} | {c['location_label']}]\n{c['text']}"
            for i, c in enumerate(chunks, start=1)
        ]
        system_prompt = (
            "You are the CampusIQ Institutional Policy Assistant. Answer the user's question ONLY using "
            "the provided institutional document excerpts. Cite the source filename and page/section in your answer. "
            "If the excerpts do not contain enough evidence to answer the question, state explicitly that the "
            "information was not found in the uploaded documents. Never invent rules, numbers, or policies."
        )
        user_prompt = (
            f"Question: {question}\n\n"
            f"Retrieved Institutional Excerpts:\n\n" + "\n\n---\n\n".join(context_blocks)
        )

        llm_resp = self.llm_service.chat_completion(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
        )

        sources = []
        seen = set()
        for c in chunks:
            key = (c["source_filename"], c["location_label"])
            if key not in seen:
                seen.add(key)
                sources.append(
                    {
                        "filename": c["source_filename"],
                        "location": c["location_label"],
                        "score": c["score"],
                    }
                )

        return {
            "answer": llm_resp.content,
            "grounded": True,
            "model_used": llm_resp.model_id,
            "sources": sources,
            "retrieved_chunks": chunks,
        }
