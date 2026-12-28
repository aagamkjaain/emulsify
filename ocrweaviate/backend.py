"""
PDF Policy Query System - FastAPI Backend (Weaviate v4 + Gemini + OCR fallback)
"""

from contextlib import asynccontextmanager
import logging
import os
import re
import tempfile
from typing import Dict, List, Optional, Tuple

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
import google.generativeai as genai
from pydantic import BaseModel
from pypdf import PdfReader
import weaviate
import weaviate.classes as wvc
from weaviate.classes.query import Filter

try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
except ImportError:
    from langchain.text_splitter import RecursiveCharacterTextSplitter

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

COLLECTION_NAME = "PolicyDocument"
MAX_UPLOAD_FILES = 3
MAX_CHUNKS_PER_SOURCE = 3
MAX_CHARS_PER_SOURCE = 2500

# Global runtime state initialized during app lifespan
client: Optional[weaviate.WeaviateClient] = None
model: Optional[genai.GenerativeModel] = None


def is_api_key_configured() -> bool:
    """Return True if a non-placeholder GOOGLE_API_KEY is present."""
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    return bool(api_key) and api_key != "your_google_api_key_here"


def init_gemini() -> Optional[genai.GenerativeModel]:
    """Initialize Gemini model if a valid API key is configured."""
    if not is_api_key_configured():
        logger.warning("⚠️ GOOGLE_API_KEY is not configured; AI answers will be disabled.")
        return None

    genai.configure(api_key=os.getenv("GOOGLE_API_KEY").strip())
    model_name = os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip()
    return genai.GenerativeModel(model_name)


def ensure_collection(weaviate_client: weaviate.WeaviateClient) -> None:
    """Create the PolicyDocument collection if it does not already exist."""
    if weaviate_client.collections.exists(COLLECTION_NAME):
        logger.info("✅ Collection '%s' already exists", COLLECTION_NAME)
        return

    weaviate_client.collections.create(
        name=COLLECTION_NAME,
        vectorizer_config=wvc.config.Configure.Vectorizer.text2vec_transformers(),
        properties=[
            wvc.config.Property(name="content", data_type=wvc.config.DataType.TEXT),
            wvc.config.Property(name="source", data_type=wvc.config.DataType.TEXT),
        ],
    )
    logger.info("✅ Created collection '%s' with v4 API", COLLECTION_NAME)


def connect_weaviate() -> Optional[weaviate.WeaviateClient]:
    """Connect to local Weaviate instance and ensure schema exists."""
    host = os.getenv("WEAVIATE_HOST", "localhost")
    port = int(os.getenv("WEAVIATE_PORT", "8080"))
    grpc_port = int(os.getenv("WEAVIATE_GRPC_PORT", "50051"))

    for skip_checks in (False, True):
        try:
            weaviate_client = weaviate.connect_to_local(
                host=host,
                port=port,
                grpc_port=grpc_port,
                skip_init_checks=skip_checks,
            )
            ensure_collection(weaviate_client)
            mode = "REST-only fallback" if skip_checks else "full gRPC+REST"
            logger.info("✅ Connected to Weaviate v4 (%s)", mode)
            return weaviate_client
        except Exception as exc:
            logger.error("❌ Weaviate connection attempt (skip_init_checks=%s) failed: %s", skip_checks, exc)

    return None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Manage Weaviate and Gemini lifecycle across application startup/shutdown."""
    global client, model
    model = init_gemini()
    client = connect_weaviate()
    yield
    if client:
        client.close()
        client = None


app = FastAPI(title="PDF Policy Query System", lifespan=lifespan)

cors_origins_raw = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
cors_origins = [origin.strip() for origin in cors_origins_raw.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# API Models
class QueryRequest(BaseModel):
    query: str


class QueryResponse(BaseModel):
    answer: str
    explanation: str
    sources: Optional[List[str]] = None
    cross_document_analysis: Optional[str] = None


class DocumentInfo(BaseModel):
    filename: str
    chunks_created: int
    text_length: int


class MultiUploadResponse(BaseModel):
    message: str
    documents: List[DocumentInfo]
    total_documents: int


def clean_text(raw_text: str) -> str:
    """Normalize whitespace and strip common page-number artifacts."""
    cleaned = re.sub(r"\bpage\s*\d+(?:\s*of\s*\d+)?\b", " ", raw_text, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _ocr_pdf_page(pdf_path: str, page_index: int) -> str:
    """Render a single PDF page and extract text via Tesseract or EasyOCR if installed."""
    try:
        import fitz  # PyMuPDF
        from PIL import Image
    except ImportError:
        return ""

    doc = fitz.open(pdf_path)
    try:
        page = doc[page_index]
        pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    finally:
        doc.close()

    try:
        import pytesseract
        return pytesseract.image_to_string(img)
    except Exception:
        pass

    try:
        import easyocr
        import numpy as np
        reader = easyocr.Reader(["en"], gpu=False)
        results = reader.readtext(np.array(img), detail=0)
        return " ".join(results)
    except Exception:
        return ""


def extract_text_from_pdf(pdf_path: str) -> str:
    """Extract text from a PDF using pypdf with automatic OCR fallback for scanned pages."""
    pdf = PdfReader(pdf_path)
    pages_text: List[str] = []

    for idx, page in enumerate(pdf.pages):
        page_text = (page.extract_text() or "").strip()
        if len(page_text) < 20:
            ocr_text = _ocr_pdf_page(pdf_path, idx).strip()
            if ocr_text:
                page_text = ocr_text
        if page_text:
            pages_text.append(page_text)

    return clean_text(" ".join(pages_text))


def parse_gemini_response(response_text: str) -> Tuple[str, str, Optional[str]]:
    """Parse structured Answer / Explanation / Cross-Document Analysis from Gemini output."""
    normalized = re.sub(r"\*\*([A-Za-z\s-]+):\*\*", r"\1:", response_text.strip())

    pattern = re.compile(
        r"Answer:\s*(.*?)(?=\n\s*Explanation:|\n\s*Cross-Document Analysis:|\Z)"
        r"(?:\n\s*Explanation:\s*(.*?)(?=\n\s*Cross-Document Analysis:|\Z))?"
        r"(?:\n\s*Cross-Document Analysis:\s*(.*))?",
        re.DOTALL | re.IGNORECASE,
    )
    match = pattern.search(normalized)
    if match and match.group(1):
        answer = match.group(1).strip()
        explanation = (match.group(2) or "").strip() or "See the answer above for details."
        cross_analysis = match.group(3).strip() if match.group(3) else None
        return answer, explanation, cross_analysis

    # Fallback: treat raw text as the answer if headings weren't followed
    if normalized:
        return normalized, "Generated directly from the uploaded document context.", None

    return (
        "Unable to generate answer",
        "There was an issue processing your question.",
        None,
    )


def delete_document_chunks(filename: str) -> int:
    """Delete all stored chunks for a given source filename."""
    if not client:
        return 0
    collection = client.collections.get(COLLECTION_NAME)
    result = collection.data.delete_many(
        where=Filter.by_property("source").equal(filename)
    )
    return getattr(result, "successful", 0) or 0


@app.get("/")
async def root():
    """Health check endpoint."""
    return {
        "message": "PDF Policy Query System",
        "status": "running",
        "weaviate": "connected" if client else "disconnected",
        "gemini": "configured" if model else "not_configured",
    }


async def process_single_pdf(file: UploadFile) -> DocumentInfo:
    """Extract, chunk, and store a single PDF file in Weaviate."""
    filename = file.filename or "untitled.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail=f"Only PDF files supported: {filename}")

    logger.info("📄 Processing %s", filename)
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail=f"Empty PDF file: {filename}")

    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as temp_file:
        temp_file.write(content)
        temp_path = temp_file.name

    try:
        text = extract_text_from_pdf(temp_path)
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)

    if not text:
        raise HTTPException(
            status_code=400,
            detail=f"No text found in PDF (and OCR unavailable or produced no text): {filename}",
        )

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50,
        length_function=len,
    )
    chunks = [chunk.strip() for chunk in splitter.split_text(text) if len(chunk.strip()) > 30]

    if not chunks:
        raise HTTPException(status_code=400, detail=f"Could not create chunks for: {filename}")

    # Replace any previous chunks for the same filename to prevent duplicates
    delete_document_chunks(filename)

    collection = client.collections.get(COLLECTION_NAME)
    stored = 0
    with collection.batch.dynamic() as batch:
        for chunk in chunks:
            batch.add_object(properties={"content": chunk, "source": filename})
            stored += 1

    if collection.batch.failed_objects:
        failed_count = len(collection.batch.failed_objects)
        logger.warning("Batch insert had %d failed objects for %s", failed_count, filename)
        stored = max(0, stored - failed_count)

    if stored == 0:
        raise HTTPException(status_code=500, detail=f"Failed to store any chunks for: {filename}")

    logger.info("✅ Stored %d chunks from %s", stored, filename)
    return DocumentInfo(
        filename=filename,
        chunks_created=stored,
        text_length=len(text),
    )


@app.post("/upload", response_model=MultiUploadResponse)
async def upload_documents(files: List[UploadFile] = File(...)):
    """Upload and process up to 3 PDFs."""
    if not client:
        raise HTTPException(status_code=503, detail="Database not available")

    if len(files) == 0:
        raise HTTPException(status_code=400, detail="At least 1 PDF file required")
    if len(files) > MAX_UPLOAD_FILES:
        raise HTTPException(status_code=400, detail=f"Maximum {MAX_UPLOAD_FILES} PDF files allowed")

    processed_docs: List[DocumentInfo] = []
    for file in files:
        processed_docs.append(await process_single_pdf(file))

    return MultiUploadResponse(
        message=f"Successfully processed {len(processed_docs)} document(s)",
        documents=processed_docs,
        total_documents=len(processed_docs),
    )


@app.post("/upload-single")
async def upload_single_document(file: UploadFile = File(...)):
    """Upload and process a single PDF (for backward compatibility)."""
    if not client:
        raise HTTPException(status_code=503, detail="Database not available")

    doc_info = await process_single_pdf(file)
    return {
        "message": f"Successfully processed {doc_info.filename}",
        "chunks_created": doc_info.chunks_created,
        "text_length": doc_info.text_length,
    }


def _search_collection(query: str, limit: int = 10):
    """Run hybrid search (vector + BM25) with automatic fallback to BM25."""
    collection = client.collections.get(COLLECTION_NAME)
    try:
        response = collection.query.hybrid(
            query=query,
            alpha=0.5,
            limit=limit,
            return_properties=["content", "source"],
        )
        return response.objects
    except Exception as hybrid_err:
        logger.warning("Hybrid search failed (%s); falling back to BM25", hybrid_err)
        response = collection.query.bm25(
            query=query,
            limit=limit,
            return_properties=["content", "source"],
        )
        return response.objects


@app.post("/query", response_model=QueryResponse)
async def query_documents(request: QueryRequest):
    """Query uploaded documents with optional cross-document analysis."""
    if not client:
        raise HTTPException(status_code=503, detail="Database not available")

    query_text = request.query.strip()
    if not query_text:
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    logger.info("🔍 Query: %s", query_text)
    documents = _search_collection(query_text, limit=10)

    if not documents:
        return QueryResponse(
            answer="No relevant information found",
            explanation=(
                "I couldn't find any information in your uploaded documents that relates to your question. "
                "Please make sure you've uploaded PDF documents and try again."
            ),
            sources=None,
        )

    # Group retrieved chunks by source document
    source_content: Dict[str, List[str]] = {}
    for doc in documents:
        content = doc.properties.get("content", "")
        source = doc.properties.get("source", "unknown")
        if content:
            source_content.setdefault(source, []).append(content)

    all_sources = list(source_content.keys())
    combined_content: List[str] = []
    for source, contents in source_content.items():
        joined = " ... ".join(contents[:MAX_CHUNKS_PER_SOURCE])[:MAX_CHARS_PER_SOURCE]
        combined_content.append(f"From {source}:\n{joined}")

    if not model:
        return QueryResponse(
            answer="AI model not configured",
            explanation=(
                "Found relevant excerpts in your documents, but GOOGLE_API_KEY is not configured "
                "to synthesize an answer."
            ),
            sources=all_sources,
        )

    if len(all_sources) > 1:
        prompt = f"""Based on content from multiple documents, answer the user's question by analyzing information across all sources.

Documents and Content:
{chr(10).join(combined_content)}

User Question: {query_text}

Please provide:
1. A comprehensive answer that considers information from all relevant documents
2. A clear explanation highlighting any differences, similarities, or complementary information across documents
3. Any conflicting information, mentioned clearly

Format your response exactly like this:
Answer: [your comprehensive answer here]
Explanation: [your detailed explanation here]
Cross-Document Analysis: [analysis of how information relates across documents]
"""
    else:
        prompt = f"""Based on this document content, answer the user's question in simple, clear language.

Document Content:
{combined_content[0]}

User Question: {query_text}

Please provide:
1. A direct, simple answer
2. A clear explanation in everyday language

Format your response exactly like this:
Answer: [your direct answer here]
Explanation: [your simple explanation here]
"""

    try:
        response = model.generate_content(prompt)
        answer, explanation, cross_analysis = parse_gemini_response(response.text or "")
        return QueryResponse(
            answer=answer,
            explanation=explanation,
            sources=all_sources,
            cross_document_analysis=cross_analysis if len(all_sources) > 1 else None,
        )
    except Exception as exc:
        logger.error("Gemini error: %s", exc)
        return QueryResponse(
            answer="Found relevant information",
            explanation=f"I found information in {len(all_sources)} document(s) that relates to your question, but AI synthesis failed.",
            sources=all_sources,
        )


@app.get("/documents")
async def list_documents():
    """List all uploaded documents with chunk counts."""
    if not client:
        raise HTTPException(status_code=503, detail="Database not available")

    try:
        collection = client.collections.get(COLLECTION_NAME)
        counts: Dict[str, int] = {}
        for obj in collection.iterator(return_properties=["source"]):
            source = obj.properties.get("source")
            if source:
                counts[source] = counts.get(source, 0) + 1

        document_details = [
            {"filename": name, "chunks_created": count}
            for name, count in sorted(counts.items())
        ]
        return {
            "documents": [d["filename"] for d in document_details],
            "document_details": document_details,
            "total_count": len(document_details),
        }
    except Exception as exc:
        logger.error("Document list error: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to retrieve document list")


@app.delete("/documents/{filename}")
async def delete_single_document(filename: str):
    """Delete a single uploaded document by filename."""
    if not client:
        raise HTTPException(status_code=503, detail="Database not available")

    try:
        deleted = delete_document_chunks(filename)
        if deleted == 0:
            raise HTTPException(status_code=404, detail=f"Document not found: {filename}")
        return {"message": f"Deleted {filename}", "chunks_deleted": deleted}
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Delete document error: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to delete document")


@app.delete("/documents")
async def clear_all_documents():
    """Clear all uploaded documents."""
    if not client:
        raise HTTPException(status_code=503, detail="Database not available")

    try:
        client.collections.delete(COLLECTION_NAME)
        ensure_collection(client)
        logger.info("✅ All documents cleared")
        return {"message": "All documents cleared successfully"}
    except Exception as exc:
        logger.error("Clear documents error: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to clear documents")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
