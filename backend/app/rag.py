"""RAG pipeline: extract -> chunk -> embed -> Chroma -> RetrievalQA (Gemini).

Heavy libraries are imported lazily so the rest of the app (login, CRUD, UI)
still works even before the AI packages / API key are set up.
"""
from pathlib import Path
from threading import Lock
from .config import (CHROMA_DIR, EMBEDDING_MODEL, GEMINI_MODEL, GOOGLE_API_KEY,
                     RELEVANCE_THRESHOLD, FALLBACK_ANSWER)


class RagError(Exception):
    """Raised for user-facing problems (missing key, unreadable file, ...)."""


_lock = Lock()
_store = None
_embeddings = None


def _get_store():
    global _store, _embeddings
    with _lock:
        if _store is None:
            from langchain_huggingface import HuggingFaceEmbeddings
            from langchain_chroma import Chroma
            _embeddings = HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL)
            _store = Chroma(
                collection_name="college_docs",
                embedding_function=_embeddings,
                persist_directory=str(CHROMA_DIR),
                collection_metadata={"hnsw:space": "cosine"},
            )
    return _store


# ---------- 1. Extract text ----------
def extract_pages(path: Path, original_name: str):
    """Return list of (page_number, text)."""
    ext = path.suffix.lower()
    pages = []
    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        for i, page in enumerate(reader.pages, start=1):
            pages.append((i, page.extract_text() or ""))
    elif ext == ".docx":
        import docx
        d = docx.Document(str(path))
        paras = [p.text for p in d.paragraphs if p.text.strip()]
        # DOCX has no fixed pages; group every 40 paragraphs as one "page"
        for i in range(0, len(paras), 40):
            pages.append((i // 40 + 1, "\n".join(paras[i:i + 40])))
    elif ext == ".txt":
        text = path.read_text(encoding="utf-8", errors="ignore")
        for i in range(0, len(text), 3000):
            pages.append((i // 3000 + 1, text[i:i + 3000]))
    pages = [(n, t) for n, t in pages if t.strip()]
    if not pages:
        raise RagError("No readable text found (scanned PDFs need OCR first).")
    return pages


# ---------- 2-4. Chunk -> embed -> store ----------
def index_document(path: Path, original_name: str, pdf_id: int) -> int:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    from langchain_core.documents import Document

    pages = extract_pages(path, original_name)
    splitter = RecursiveCharacterTextSplitter(chunk_size=900, chunk_overlap=150)
    docs = []
    for page_no, text in pages:
        for chunk in splitter.split_text(text):
            docs.append(Document(page_content=chunk,
                                 metadata={"source": original_name, "page": page_no, "pdf_id": pdf_id}))
    try:
        _get_store().add_documents(docs)
    except Exception as e:
        raise RagError(f"Could not create embeddings: {e}")
    return len(docs)


def delete_document(pdf_id: int) -> None:
    try:
        _get_store()._collection.delete(where={"pdf_id": pdf_id})
    except Exception:
        pass  # AI packages not installed yet / nothing indexed


# ---------- 5. Answer ----------
PROMPT = """You are the College Helpdesk assistant. Answer the student's question
using ONLY the context below. If the context does not contain the answer, reply exactly:
"{fallback}"
Keep the answer clear and short.

Context:
{{context}}

Question: {{question}}

Answer:""".format(fallback=FALLBACK_ANSWER)


def answer_question(question: str) -> dict:
    if not GOOGLE_API_KEY:
        raise RagError("GOOGLE_API_KEY is not set. Add it to the .env file and restart the server.")
    try:
        store = _get_store()
        retriever = store.as_retriever(
            search_type="similarity_score_threshold",
            search_kwargs={"k": 4, "score_threshold": RELEVANCE_THRESHOLD},
        )
        docs = retriever.invoke(question)
        if not docs:
            return {"answer": FALLBACK_ANSWER, "sources": []}

        from langchain.chains import RetrievalQA
        from langchain_core.prompts import PromptTemplate
        from langchain_google_genai import ChatGoogleGenerativeAI

        llm = ChatGoogleGenerativeAI(model=GEMINI_MODEL, google_api_key=GOOGLE_API_KEY, temperature=0)
        qa = RetrievalQA.from_chain_type(
            llm=llm, chain_type="stuff", retriever=retriever, return_source_documents=True,
            chain_type_kwargs={"prompt": PromptTemplate.from_template(PROMPT)},
        )
        result = qa.invoke({"query": question})
    except RagError:
        raise
    except Exception as e:
        raise RagError(f"AI service error: {e}")

    answer = (result["result"] or "").strip() or FALLBACK_ANSWER
    if answer.strip('" ') == FALLBACK_ANSWER.strip('" '):
        return {"answer": FALLBACK_ANSWER, "sources": []}
    seen, sources = set(), []
    for d in result["source_documents"]:
        key = (d.metadata.get("source"), d.metadata.get("page"))
        if key not in seen:
            seen.add(key)
            sources.append({"file": key[0], "page": key[1]})
    return {"answer": answer, "sources": sources}
