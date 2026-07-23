import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from qdrant_client import QdrantClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool


PROJECT_DIR = Path(__file__).resolve().parents[1] / "agent_flow"
sys.path.insert(0, str(PROJECT_DIR))

from api import create_app
from persistence.models import Base
from rag import (
    HashingEmbeddingProvider,
    PendingQARepository,
    QAReviewService,
    QdrantKnowledgeStore,
    RagService,
)


class RagAPITest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.repository = PendingQARepository(self.engine)
        self.store = QdrantKnowledgeStore(
            QdrantClient(":memory:"),
            HashingEmbeddingProvider(dimension=128),
        )
        self.store.ensure_collections()
        self.rag = RagService(
            self.store,
            pending_qa_repository=self.repository,
            qa_score_threshold=0.80,
            document_score_threshold=0.05,
        )
        self.review = QAReviewService(self.repository, self.store)
        self.client = TestClient(
            create_app(
                rag_service=self.rag,
                qa_repository=self.repository,
                qa_review_service=self.review,
                admin_api_key="admin-test-key",
            )
        )

    def tearDown(self):
        self.store.client.close()
        self.engine.dispose()

    def test_admin_review_requires_admin_key(self):
        item = self.repository.create("default", "价格？", "299 元")

        response = self.client.post(
            f"/api/v1/admin/qa/{item.id}/review",
            json={"decision": "approved", "note": "准确"},
        )

        self.assertEqual(401, response.status_code)
        self.assertEqual("ADMIN_UNAUTHORIZED", response.json()["code"])

    def test_admin_can_list_and_approve_then_rag_uses_cache(self):
        item = self.repository.create(
            "default",
            "企业版价格是多少？",
            "企业版每月 299 元。",
            "DOC-PRICE",
        )
        headers = {"X-Admin-Key": "admin-test-key", "X-Admin-ID": "reviewer-1"}

        listing = self.client.get("/api/v1/admin/qa?status=pending", headers=headers)
        review = self.client.post(
            f"/api/v1/admin/qa/{item.id}/review",
            headers=headers,
            json={"decision": "approved", "note": "已核对价格表"},
        )
        search = self.client.post(
            "/api/v1/rag/search",
            json={"query": "企业版价格是多少？"},
        )

        self.assertEqual(200, listing.status_code)
        self.assertEqual(item.id, listing.json()[0]["id"])
        self.assertEqual("approved", review.json()["status"])
        self.assertEqual("reviewer-1", review.json()["reviewer_id"])
        self.assertEqual("qa_cache", search.json()["mode"])
        self.assertEqual("企业版每月 299 元。", search.json()["answer"])

    def test_review_unknown_qa_returns_404(self):
        response = self.client.post(
            "/api/v1/admin/qa/999/review",
            headers={"X-Admin-Key": "admin-test-key", "X-Admin-ID": "reviewer-1"},
            json={"decision": "rejected"},
        )

        self.assertEqual(404, response.status_code)
        self.assertEqual("QA_NOT_FOUND", response.json()["code"])


if __name__ == "__main__":
    unittest.main()
