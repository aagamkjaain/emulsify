# 🏛️ PDF Policy Query System (`ocrweaviate`)

**Full-stack system for querying policy documents using Weaviate v4 + Gemini + PDF/OCR extraction**

Transform complex policy documents into clear, understandable answers with cross-document analysis.

## ✨ Features

- **📄 PDF Extraction with OCR Fallback**: Extracts text with `pypdf` and automatically falls back to `PyMuPDF` + `pytesseract` / `easyocr` on scanned pages when installed.
- **🔍 Hybrid Search**: Combines Weaviate vector similarity (`text2vec-transformers`) and BM25 keyword search (with automatic BM25 fallback).
- **🔄 Cross-Document Analysis**: Upload up to 3 PDFs per batch and compare answers across documents.
- **👶 Plain-Language Answers**: Uses Google Gemini (`gemini-2.0-flash` by default) to return direct answers and clear explanations.

## 🚀 Quick Start

### 1. Prerequisites

- Python 3.9+
- Node.js 16+
- Docker & Docker Compose
- Google AI API Key

### 2. Installation

```bash
# Install Python dependencies
pip install -r requirements.txt

# Install frontend dependencies
cd frontend
npm install
cd ..
```

### 3. Configuration

Create a `.env` file (or copy from `../.env.example`):

```env
GOOGLE_API_KEY=your_google_api_key_here
```

### 4. Start the System

```bash
# Automated startup (Weaviate + FastAPI backend)
python run_system.py
```

Or manually:

```bash
docker compose up -d
python backend.py
```

And in another terminal, start the frontend:

```bash
cd frontend && npm start
```

- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **API Documentation**: http://localhost:8000/docs

## 🔍 API Endpoints

- `GET /` — Health check (backend, Weaviate, and Gemini configuration status)
- `POST /upload` — Upload and index up to 3 PDFs (`files` multipart field)
- `POST /upload-single` — Upload and index 1 PDF (`file` multipart field)
- `POST /query` — Query indexed documents (`{"query": "..."}`)
- `GET /documents` — List indexed documents and chunk counts
- `DELETE /documents/{filename}` — Delete a single indexed document
- `DELETE /documents` — Clear all indexed documents

## 🧪 Running Tests

```bash
python -m unittest discover -s tests
```
