# EMULSIFY

![Status](https://img.shields.io/badge/Status-Active-success?style=for-the-badge&logo=activity&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)

**Emulsify** is an advanced Retrieval Augmented Generation (RAG) pipeline designed to ingest complex PDF documents. It leverages PaddleOCR for high-fidelity text extraction, LangChain for structural processing, Google's Gemini Pro for semantic understanding, and Weaviate for vector storage.

---

## ⚡ Tech Stack

### **Frontend & Backend**
![React](https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![Flask](https://img.shields.io/badge/Flask-000000?style=for-the-badge&logo=flask&logoColor=white)
![Node.js](https://img.shields.io/badge/Node.js-339933?style=for-the-badge&logo=nodedotjs&logoColor=white)

### **AI & NLP Pipeline**
![PaddleOCR](https://img.shields.io/badge/PaddleOCR-OCR_Engine-blue?style=for-the-badge)
![LangChain](https://img.shields.io/badge/LangChain-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white)
![Google Gemini](https://img.shields.io/badge/Google_Gemini-8E75B2?style=for-the-badge&logo=google&logoColor=white)

### **Database & Infrastructure**
![Weaviate](https://img.shields.io/badge/Weaviate-Vector_DB-green?style=for-the-badge)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)

---

## 🔮 Features

* **📄 Intelligent Extraction:** Uses **PaddleOCR** to accurately extract text from scanned or complex PDFs where standard parsers fail.
* **🧩 Smart Chunking:** Implements **LangChain's** `RecursiveCharacterTextSplitter` to maintain context across data segments.
* **🧠 Semantic Categorization:** Utilizes **Google Gemini Pro** to analyze and tag chunks with semantic categories before storage.
* **🔍 Vector Search:** Stores embeddings in **Weaviate** for high-speed, context-aware retrieval.
* **🖥️ Modern UI:** A clean **React** interface backed by a **Flask** API for seamless document processing.

---

## ⚙️ Architecture

1.  **Ingestion:** PDF uploaded via React Frontend.
2.  **OCR Processing:** PaddleOCR scans the document and extracts raw text.
3.  **Fragmentation:** Extracted text is split into manageable chunks via LangChain.
4.  **Enrichment:** Gemini Pro analyzes each chunk to determine its semantic category.
5.  **Storage:** Chunks and metadata are vectorized and stored in the Weaviate container.
6.  **Retrieval:** User queries are expanded using Gemini and matched against the Weaviate index.

---

## 🚀 Setup & Installation

### 1. Prerequisites
* Docker & Docker Compose
* Python 3.8+
* Node.js & npm

### 2. Environment Configuration
Create a `.env` file in the root directory:

```env
GOOGLE_API_KEY=your_google_api_key_here
WEAVIATE_URL=http://localhost:8080
WEAVIATE_API_KEY=your_weaviate_api_key

