from __future__ import annotations

import io
import math
import re
from pathlib import Path
from typing import Iterable, Optional
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import settings
from app.schemas.agent_contracts import PolicyCitation


def _split_text_pages(content: str) -> list[tuple[int, str]]:
    """Split plain text/markdown by explicit 'Page N' markers for accurate citations."""
    pages: list[tuple[int, str]] = []
    current_page = 1
    buffer: list[str] = []
    for line in content.splitlines():
        m = re.match(r"^\s*Page\s+(\d+)\b", line, re.IGNORECASE)
        if m and int(m.group(1)) != current_page and buffer:
            pages.append((current_page, "\n".join(buffer)))
            buffer = [line]
            current_page = int(m.group(1))
        else:
            if m:
                current_page = int(m.group(1))
            buffer.append(line)
    if buffer:
        pages.append((current_page, "\n".join(buffer)))
    return pages or [(1, content)]


def extract_pages_from_bytes(filename: str, content: bytes) -> list[tuple[int, str]]:
    """Parse PDF, DOCX, or TXT/MD bytes into (page_number, text) tuples."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        try:
            import fitz  # PyMuPDF

            doc = fitz.open(stream=content, filetype="pdf")
            return [(idx + 1, page.get_text("text")) for idx, page in enumerate(doc)]
        except ImportError:
            return []
    if suffix == ".docx":
        try:
            import docx  # python-docx

            document = docx.Document(io.BytesIO(content))
            full_text = "\n".join(p.text for p in document.paragraphs if p.text.strip())
            return [(1, full_text)]
        except ImportError:
            return []
    decoded = content.decode("utf-8", errors="ignore")
    return _split_text_pages(decoded)


def _extract_text_pages(file_path: Path) -> list[tuple[int, str]]:
    """Parse a local PDF, DOCX, or TXT/MD file into (page_number, text) tuples."""
    return extract_pages_from_bytes(file_path.name, file_path.read_bytes())


def _extract_clause_label(text: str) -> str:
    m = re.search(r"(Clause\s+\d+(?:\.\d+)?|Article\s+\d+(?:\.\d+)?|SECTION\s+\d+[^\n]*)", text, re.IGNORECASE)
    return m.group(1).strip() if m else "Policy Extract"


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class PolicyVectorStore:
    """Zero-cost deterministic lexical TF-cosine RAG store backed by bundled docs + SQL DB."""

    def __init__(self, documents_dir: str | None = None):
        self.documents_dir = Path(documents_dir or settings.documents_dir)
        self._chunks: list[dict] = []
        self._initialized = False

    def _chunk_pages(self, splitter: RecursiveCharacterTextSplitter, doc_name: str, doc_stem: str, pages: Iterable[tuple[int, str]]) -> list[dict]:
        out: list[dict] = []
        for page_num, page_text in pages:
            for idx, chunk_text in enumerate(splitter.split_text(page_text)):
                if not chunk_text.strip():
                    continue
                out.append(
                    {
                        "id": f"{doc_stem}_p{page_num}_c{idx}",
                        "doc_name": doc_name,
                        "page": int(page_num),
                        "clause": _extract_clause_label(chunk_text),
                        "text": chunk_text.strip(),
                        "tokens": _tokenize(chunk_text),
                    }
                )
        return out

    def ingest_documents(self, force: bool = False, db_docs: Optional[list] = None) -> int:
        if self._initialized and not force:
            return len(self._chunks)

        splitter = RecursiveCharacterTextSplitter(chunk_size=550, chunk_overlap=80)
        chunks: list[dict] = []

        if self.documents_dir.exists():
            for file_path in sorted(self.documents_dir.iterdir()):
                if file_path.suffix.lower() not in {".txt", ".md", ".pdf", ".docx"}:
                    continue
                pages = _extract_text_pages(file_path)
                chunks.extend(self._chunk_pages(splitter, file_path.name, file_path.stem, pages))

        # Load uploaded policy documents persisted in SQL DB (for serverless persistence)
        loaded_db_docs = db_docs
        if loaded_db_docs is None:
            try:
                from app.db.models import PolicyDocument
                from app.db.session import session_scope

                with session_scope() as db:
                    loaded_db_docs = [
                        (d.doc_name, d.doc_id, d.pages_json)
                        for d in db.query(PolicyDocument).order_by(PolicyDocument.created_at.asc()).all()
                    ]
            except Exception:
                loaded_db_docs = []

        for item in loaded_db_docs or []:
            if isinstance(item, tuple):
                doc_name, doc_id, pages_json = item
            else:
                doc_name, doc_id, pages_json = item.doc_name, item.doc_id, item.pages_json
            pages = [(int(p[0]), str(p[1])) for p in (pages_json or [])]
            chunks.extend(self._chunk_pages(splitter, doc_name, doc_id, pages))

        self._chunks = chunks
        self._initialized = True
        return len(self._chunks)

    @property
    def backend_name(self) -> str:
        return "lexical_tfidf"

    def search(self, query: str, top_k: int = 3) -> list[PolicyCitation]:
        if not self._initialized:
            self.ingest_documents()
        if not self._chunks:
            return []

        q_tokens = _tokenize(query)
        if not q_tokens:
            return []
        q_counts: dict[str, int] = {}
        for t in q_tokens:
            q_counts[t] = q_counts.get(t, 0) + 1
        q_norm = math.sqrt(sum(v * v for v in q_counts.values()))

        scored: list[tuple[float, dict]] = []
        for chunk in self._chunks:
            c_counts: dict[str, int] = {}
            for t in chunk["tokens"]:
                c_counts[t] = c_counts.get(t, 0) + 1
            dot = sum(q_counts[t] * c_counts.get(t, 0) for t in q_counts)
            c_norm = math.sqrt(sum(v * v for v in c_counts.values())) or 1.0
            score = dot / (q_norm * c_norm) if q_norm else 0.0
            if score > 0:
                scored.append((score, chunk))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            PolicyCitation(
                doc_name=chunk["doc_name"],
                page=chunk["page"],
                clause=chunk["clause"],
                snippet=chunk["text"],
                score=round(score, 3),
            )
            for score, chunk in scored[:top_k]
        ]


policy_store = PolicyVectorStore()
