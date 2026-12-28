"""Integration tests for FastAPI routes in ocrweaviate/backend.py using TestClient."""

import os
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

# Stub weaviate and google.generativeai if not installed in the test venv
for mod_name in ("google", "google.generativeai", "weaviate", "weaviate.classes", "weaviate.classes.query"):
    if mod_name not in sys.modules:
        sys.modules[mod_name] = types.ModuleType(mod_name)

if not hasattr(sys.modules["google.generativeai"], "configure"):
    sys.modules["google.generativeai"].configure = MagicMock()
    sys.modules["google.generativeai"].GenerativeModel = MagicMock()
if not hasattr(sys.modules["weaviate"], "WeaviateClient"):
    sys.modules["weaviate"].WeaviateClient = object
    sys.modules["weaviate"].connect_to_local = MagicMock()
if not hasattr(sys.modules["weaviate.classes"], "config"):
    sys.modules["weaviate.classes"].config = MagicMock()
if not hasattr(sys.modules["weaviate.classes.query"], "Filter"):
    sys.modules["weaviate.classes.query"].Filter = MagicMock()

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import backend  # noqa: E402


class FakeWeaviateObj:
    def __init__(self, properties):
        self.properties = properties


class FakeBatchContext:
    def __init__(self, stored_items):
        self._stored_items = stored_items

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return False

    def add_object(self, properties):
        self._stored_items.append(properties)


class FakeCollection:
    def __init__(self):
        self.items = []
        self.batch = MagicMock()
        self.batch.failed_objects = []
        self.batch.dynamic.side_effect = lambda: FakeBatchContext(self.items)
        self.data = MagicMock()
        self.data.delete_many.side_effect = self._delete_many
        self.query = MagicMock()
        self.query.hybrid.side_effect = self._search
        self.query.bm25.side_effect = self._search

    def _delete_many(self, where=None):
        res = MagicMock()
        res.successful = len(self.items)
        self.items.clear()
        return res

    def _search(self, query, **kwargs):
        res = MagicMock()
        res.objects = [FakeWeaviateObj(item) for item in self.items[: kwargs.get("limit", 10)]]
        return res

    def iterator(self, return_properties=None):
        return [FakeWeaviateObj(item) for item in self.items]


class TestFastAPIRoutes(unittest.TestCase):
    """Test FastAPI endpoints with real FastAPI/pypdf/splitter and mocked Weaviate/Gemini."""

    def setUp(self):
        self.collection = FakeCollection()
        self.fake_client = MagicMock()
        self.fake_client.collections.get.return_value = self.collection
        self.fake_client.collections.exists.return_value = True

        self.fake_model = MagicMock()
        self.fake_model.generate_content.return_value = MagicMock(
            text=(
                "Answer: Hospitalization is covered up to the policy sum insured.\n"
                "Explanation: Inpatient expenses are reimbursed subject to policy terms.\n"
                "Cross-Document Analysis: Both policies cover inpatient care."
            )
        )

        self.connect_patch = patch.object(backend, "connect_weaviate", return_value=self.fake_client)
        self.gemini_patch = patch.object(backend, "init_gemini", return_value=self.fake_model)
        self.connect_patch.start()
        self.gemini_patch.start()
        self.client = TestClient(backend.app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.connect_patch.stop()
        self.gemini_patch.stop()

    def test_health_endpoint(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(
            res.json(),
            {
                "message": "PDF Policy Query System",
                "status": "running",
                "weaviate": "connected",
                "gemini": "configured",
            },
        )

    def test_upload_rejects_non_pdf(self):
        res = self.client.post(
            "/upload",
            files=[("files", ("notes.txt", b"hello world", "text/plain"))],
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("Only PDF files supported", res.json()["detail"])

    def test_upload_real_sample_pdf_and_query(self):
        sample_pdf = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "dataset", "BAJHLIP23020V012223.pdf")
        )
        if not os.path.exists(sample_pdf):
            self.skipTest("Sample PDF not present in dataset/")

        with open(sample_pdf, "rb") as f:
            upload_res = self.client.post(
                "/upload",
                files=[("files", ("BAJHLIP23020V012223.pdf", f, "application/pdf"))],
            )
        self.assertEqual(upload_res.status_code, 200)
        data = upload_res.json()
        self.assertEqual(data["total_documents"], 1)
        self.assertGreater(data["documents"][0]["chunks_created"], 0)

        # Verify /documents reflects the uploaded PDF
        docs_res = self.client.get("/documents")
        self.assertEqual(docs_res.status_code, 200)
        self.assertEqual(docs_res.json()["documents"], ["BAJHLIP23020V012223.pdf"])

        # Query the uploaded document
        query_res = self.client.post("/query", json={"query": "What is covered?"})
        self.assertEqual(query_res.status_code, 200)
        qdata = query_res.json()
        self.assertIn("Hospitalization is covered", qdata["answer"])
        self.assertEqual(qdata["sources"], ["BAJHLIP23020V012223.pdf"])

        # Delete the document
        del_res = self.client.delete("/documents/BAJHLIP23020V012223.pdf")
        self.assertEqual(del_res.status_code, 200)
        self.assertGreater(del_res.json()["chunks_deleted"], 0)

    def test_query_empty_string_returns_400(self):
        res = self.client.post("/query", json={"query": "   "})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["detail"], "Query cannot be empty")

    def test_clear_all_documents(self):
        res = self.client.delete("/documents")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["message"], "All documents cleared successfully")


if __name__ == "__main__":
    unittest.main()
