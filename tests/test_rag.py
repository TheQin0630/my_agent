import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from qdrant_client import QdrantClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool


PROJECT_DIR = Path(__file__).resolve().parents[1] / "agent_flow"
sys.path.insert(0, str(PROJECT_DIR))

from agents import MultiAgentOrchestrator
from knowledge_pipeline import DocumentIngestionService, LocalDocumentStorage, ParserRegistry
from knowledge_pipeline.models import DocumentChunk, DocumentRecord
from memory import SessionState
from observability import TelemetryCollector
from persistence.models import Base
from rag import (
    HashingEmbeddingProvider,
    OpenAIEmbeddingProvider,
    PendingQARepository,
    QAReviewService,
    QdrantKnowledgeStore,
    RagService,
)


def build_record(document_id: str, text: str) -> DocumentRecord:
    chunk = DocumentChunk(
        chunk_id=f"CHK-{document_id}",
        source_name="policy.md",
        text=text,
        page_number=3,
        metadata={"block_kind": "paragraph"},
    )
    return DocumentRecord(
        document_id=document_id,
        filename="policy.md",
        status="PROCESSED",
        document_type="markdown",
        storage_path="data/uploads/policy.md",
        chunk_count=1,
        used_ocr=False,
        chunks=[chunk],
    )


class HashingEmbeddingProviderTest(unittest.TestCase):
    def test_embedding_is_deterministic_normalized_and_fixed_dimension(self):
        provider = HashingEmbeddingProvider(dimension=64)

        first = provider.embed_query("退款政策")
        second = provider.embed_query("退款政策")

        self.assertEqual(64, len(first))
        self.assertEqual(first, second)
        self.assertAlmostEqual(1.0, sum(value * value for value in first), places=6)

    def test_remote_embedding_emits_dependency_metric(self):
        telemetry = TelemetryCollector()
        provider = OpenAIEmbeddingProvider(
            base_url="https://embedding.example.com/v1",
            api_key="test-key",
            model="bge-m3",
            dimension=3,
            telemetry=telemetry,
        )
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "data": [{"index": 0, "embedding": [1.0, 0.0, 0.0]}]
        }

        with patch("rag.embeddings.httpx.post", return_value=response):
            vector = provider.embed_query("测试")

        self.assertEqual([1.0, 0.0, 0.0], vector)
        self.assertIn("embedding", telemetry.summary()["dependencies"]["by_dependency"])


class QdrantKnowledgeStoreTest(unittest.TestCase):
    def setUp(self):
        self.embedder = HashingEmbeddingProvider(dimension=128)
        self.store = QdrantKnowledgeStore(
            client=QdrantClient(":memory:"),
            embedding_provider=self.embedder,
        )
        self.store.ensure_collections()

    def tearDown(self):
        self.store.client.close()

    def test_document_search_returns_source_metadata_and_is_tenant_scoped(self):
        self.store.index_document("tenant-a", build_record("A", "退款应在付款后七天内申请。"))
        self.store.index_document("tenant-b", build_record("B", "退款可以在三十天内申请。"))

        hits = self.store.search_documents("tenant-a", "退款七天", limit=5)

        self.assertEqual(1, len(hits))
        self.assertEqual("A", hits[0].document_id)
        self.assertEqual("policy.md", hits[0].source_name)
        self.assertEqual(3, hits[0].page_number)

    def test_approved_qa_can_be_retrieved_from_cache(self):
        self.store.upsert_approved_qa(
            qa_id=7,
            tenant_id="default",
            question="企业版价格是多少？",
            answer="企业版每月 299 元。",
            source_document_id="DOC-PRICE",
        )

        hits = self.store.search_qa("default", "企业版价格", limit=3)

        self.assertEqual(1, len(hits))
        self.assertEqual("企业版每月 299 元。", hits[0].answer)
        self.assertEqual(7, hits[0].qa_id)

    def test_qdrant_operations_emit_dependency_metrics(self):
        telemetry = TelemetryCollector()
        store = QdrantKnowledgeStore(
            client=QdrantClient(":memory:"),
            embedding_provider=self.embedder,
            telemetry=telemetry,
        )
        store.ensure_collections()
        store.index_document("default", build_record("METRIC", "监控测试知识。"))
        store.search_documents("default", "监控", limit=1)

        summary = telemetry.summary()

        self.assertGreaterEqual(summary["dependencies"]["total_calls"], 3)
        self.assertIn("qdrant", summary["dependencies"]["by_dependency"])
        store.client.close()


class RagWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.repository = PendingQARepository(self.engine)
        self.store = QdrantKnowledgeStore(
            client=QdrantClient(":memory:"),
            embedding_provider=HashingEmbeddingProvider(dimension=128),
        )
        self.store.ensure_collections()
        self.rag = RagService(
            store=self.store,
            pending_qa_repository=self.repository,
            qa_score_threshold=0.80,
            document_score_threshold=0.05,
        )

    def tearDown(self):
        self.store.client.close()
        self.engine.dispose()

    def test_rag_search_uses_document_and_creates_pending_qa(self):
        self.store.index_document(
            "default",
            build_record("DOC-REFUND", "退款政策：付款后七天内可以申请退款。"),
        )

        result = self.rag.answer("退款要在几天内申请？", tenant_id="default")

        self.assertEqual("rag", result.mode)
        self.assertIn("七天", result.answer)
        self.assertEqual("DOC-REFUND", result.sources[0].document_id)
        pending = self.repository.list(status="pending")
        self.assertEqual(1, len(pending))
        self.assertEqual("退款要在几天内申请？", pending[0].question)

    def test_ingestion_indexes_processed_chunks_automatically(self):
        import tempfile

        with tempfile.TemporaryDirectory() as temp_dir:
            ingestion = DocumentIngestionService(
                parser_registry=ParserRegistry.default(),
                storage=LocalDocumentStorage(Path(temp_dir)),
                document_indexer=self.store,
            )

            ingestion.ingest(
                "install.md",
                "# 安装\n企业版需要 Python 3.11。".encode("utf-8"),
                tenant_id="default",
            )

        hits = self.store.search_documents("default", "Python 版本", limit=3)
        self.assertGreater(len(hits), 0)
        self.assertIn("Python 3.11", hits[0].text)

    def test_review_approval_enables_qa_cache_hit(self):
        pending = self.repository.create(
            tenant_id="default",
            question="退款期限是多久？",
            answer="付款后七天内。",
            source_document_id="DOC-REFUND",
        )
        review_service = QAReviewService(self.repository, self.store)

        approved = review_service.review(
            pending.id,
            decision="approved",
            reviewer_id="admin-1",
            note="答案准确",
        )
        result = self.rag.answer("退款期限是多久？", tenant_id="default")

        self.assertEqual("approved", approved.status)
        self.assertEqual("admin-1", approved.reviewer_id)
        self.assertEqual("qa_cache", result.mode)
        self.assertEqual("付款后七天内。", result.answer)

    def test_review_rejection_does_not_write_qa_cache(self):
        pending = self.repository.create(
            tenant_id="default",
            question="错误问题",
            answer="错误答案",
        )
        review_service = QAReviewService(self.repository, self.store)

        rejected = review_service.review(
            pending.id,
            decision="rejected",
            reviewer_id="admin-1",
            note="来源不足",
        )

        self.assertEqual("rejected", rejected.status)
        self.assertEqual([], self.store.search_qa("default", "错误问题", limit=3))

    def test_pending_question_is_deduplicated(self):
        first = self.repository.create(
            tenant_id="default",
            question=" 退款期限 是多久？ ",
            answer="七天",
        )
        second = self.repository.create(
            tenant_id="default",
            question="退款期限 是多久？",
            answer="更新为七天内",
        )

        self.assertEqual(first.id, second.id)
        self.assertEqual(1, len(self.repository.list(status="pending")))

    def test_business_agent_uses_rag_after_local_knowledge_miss(self):
        self.store.index_document(
            "default",
            build_record("DOC-LIMIT", "企业版套餐最多支持 500 个成员。"),
        )
        orchestrator = MultiAgentOrchestrator(rag_service=self.rag)

        result = orchestrator.handle(
            "企业版最多支持多少成员？",
            SessionState(session_id="rag-agent"),
        )

        self.assertEqual("SalesAgent", result.route.target_agent)
        self.assertIn("500", result.answer)
        tool_traces = [item for item in result.trace if item.step_name == "tool_call"]
        self.assertEqual(
            ["knowledge_search", "rag_search"],
            [item.details["tool_name"] for item in tool_traces],
        )


if __name__ == "__main__":
    unittest.main()
