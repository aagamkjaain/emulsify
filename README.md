# EMULSIFY

![Status](https://img.shields.io/badge/Status-Active-success?style=for-the-badge&logo=activity&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)

**Emulsify** is a Retrieval Augmented Generation (RAG) pipeline designed to ingest, index, and query complex PDF documents (such as insurance policies). It combines PDF text extraction with optional OCR fallback, LangChain chunking, Weaviate vector/hybrid search, and Google Gemini for semantic analysis and plain-language answers.

---

## ⚡ Tech Stack

- **Full-Stack App (`ocrweaviate/`):** React frontend + FastAPI backend
- **Prototype UI (`app.py`):** Streamlit single-file app
- **AI & NLP Pipeline:** LangChain text splitters, Google Gemini (`gemini-2.0-flash`), `pypdf` + optional `PyMuPDF` / `pytesseract` / `easyocr` OCR fallback
- **Database & Infrastructure:** Weaviate (`text2vec-transformers`) + Docker Compose

---

## 📁 Project Structure

```text
Emulsify-/
├── app.py                     # Standalone Streamlit prototype
├── requirements.txt           # Dependencies for Streamlit prototype
├── docker-compose.yml         # Weaviate + text2vec-transformers services
├── .env.example               # Environment variable template
├── dataset/                   # Sample PDF policy documents
└── ocrweaviate/               # Full-stack FastAPI + React application
    ├── backend.py             # FastAPI server (Weaviate v4 + Gemini + OCR)
    ├── run_system.py          # Automated startup & health check script
    ├── requirements.txt       # Backend Python dependencies
    ├── docker-compose.yml     # Weaviate + text2vec-transformers services
    ├── tests/                 # Backend unit tests
    └── frontend/              # React web UI
```

---

## 🚀 Setup & Installation

### 1. Prerequisites
- Docker & Docker Compose
- Python 3.9+
- Node.js 16+ & npm (for the React frontend)

### 2. Environment Configuration
Copy `.env.example` to `.env` and add your Google AI API key:

```bash
cp .env.example .env
```

```env
GOOGLE_API_KEY=your_google_api_key_here
GEMINI_MODEL=gemini-2.0-flash
WEAVIATE_HOST=localhost
WEAVIATE_PORT=8080
WEAVIATE_GRPC_PORT=50051
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
```

### 3. Run the Full-Stack App (`ocrweaviate/`)

```bash
cd ocrweaviate
pip install -r requirements.txt
python run_system.py
```

In a second terminal, start the React frontend:

```bash
cd ocrweaviate/frontend
npm install
npm start
```

- **Frontend:** http://localhost:3000
- **Backend API:** http://localhost:8000
- **Swagger Docs:** http://localhost:8000/docs

### 4. Run the Streamlit Prototype (Optional)

```bash
docker compose up -d
pip install -r requirements.txt
streamlit run app.py
```
