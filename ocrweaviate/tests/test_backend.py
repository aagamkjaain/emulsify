"""Unit tests for ocrweaviate/backend.py helpers and configuration."""

import os
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

# Provide lightweight stub modules if backend runtime dependencies are not installed
for mod_name in (
    "dotenv",
    "fastapi",
    "fastapi.middleware",
    "fastapi.middleware.cors",
    "google",
    "google.generativeai",
    "pydantic",
    "pypdf",
    "weaviate",
    "weaviate.classes",
    "weaviate.classes.query",
    "langchain_text_splitters",
):
    if mod_name not in sys.modules:
        sys.modules[mod_name] = types.ModuleType(mod_name)

# Populate minimal attributes needed at import time
sys.modules["dotenv"].load_dotenv = lambda *a, **kw: None
sys.modules["google.generativeai"].configure = MagicMock()
sys.modules["google.generativeai"].GenerativeModel = MagicMock()
sys.modules["pypdf"].PdfReader = MagicMock()
sys.modules["weaviate"].WeaviateClient = object
sys.modules["weaviate.classes.query"].Filter = MagicMock()
sys.modules["langchain_text_splitters"].RecursiveCharacterTextSplitter = MagicMock()

if not hasattr(sys.modules["pydantic"], "BaseModel"):
    class _BaseModel:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)
    sys.modules["pydantic"].BaseModel = _BaseModel

if not hasattr(sys.modules["fastapi"], "FastAPI"):
    class _FastAPI:
        def __init__(self, *a, **kw):
            pass
        def add_middleware(self, *a, **kw):
            pass
        def get(self, *a, **kw):
            return lambda fn: fn
        def post(self, *a, **kw):
            return lambda fn: fn
        def delete(self, *a, **kw):
            return lambda fn: fn
    sys.modules["fastapi"].FastAPI = _FastAPI
    sys.modules["fastapi"].File = lambda *a, **kw: None
    sys.modules["fastapi"].UploadFile = object
    sys.modules["fastapi"].HTTPException = Exception
    sys.modules["fastapi.middleware.cors"].CORSMiddleware = object

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import backend  # noqa: E402


class TestBackendHelpers(unittest.TestCase):
    """Tests for text cleaning, response parsing, and API key validation."""

    def test_clean_text_removes_page_numbers_and_extra_whitespace(self):
        raw = "Hello   world.\n\nPage 1 of 5\n  Coverage  is   active.  page 2 "
        self.assertEqual(backend.clean_text(raw), "Hello world. Coverage is active.")

    def test_parse_gemini_response_standard_format(self):
        text = (
            "Answer: Your deductible is $500.\n"
            "Explanation: You pay the first $500 before insurance covers the rest.\n"
            "Cross-Document Analysis: Policy A has a $500 deductible while Policy B has $1,000."
        )
        answer, explanation, cross = backend.parse_gemini_response(text)
        self.assertEqual(answer, "Your deductible is $500.")
        self.assertEqual(explanation, "You pay the first $500 before insurance covers the rest.")
        self.assertEqual(cross, "Policy A has a $500 deductible while Policy B has $1,000.")

    def test_parse_gemini_response_markdown_bold_headings(self):
        text = (
            "**Answer:** Dental is covered up to $1,500.\n"
            "**Explanation:** Routine cleanings and fillings are included."
        )
        answer, explanation, cross = backend.parse_gemini_response(text)
        self.assertEqual(answer, "Dental is covered up to $1,500.")
        self.assertEqual(explanation, "Routine cleanings and fillings are included.")
        self.assertIsNone(cross)

    def test_parse_gemini_response_unstructured_fallback(self):
        text = "Yes, emergency care is covered 24/7."
        answer, explanation, cross = backend.parse_gemini_response(text)
        self.assertEqual(answer, "Yes, emergency care is covered 24/7.")
        self.assertIn("Generated directly", explanation)
        self.assertIsNone(cross)

    def test_is_api_key_configured(self):
        with patch.dict(os.environ, {"GOOGLE_API_KEY": ""}, clear=False):
            self.assertFalse(backend.is_api_key_configured())
        with patch.dict(os.environ, {"GOOGLE_API_KEY": "your_google_api_key_here"}, clear=False):
            self.assertFalse(backend.is_api_key_configured())
        with patch.dict(os.environ, {"GOOGLE_API_KEY": "real-key-123"}, clear=False):
            self.assertTrue(backend.is_api_key_configured())


if __name__ == "__main__":
    unittest.main()
