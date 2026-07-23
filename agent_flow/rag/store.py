import os
from time import perf_counter
from typing import Callable, TypeVar
from uuid import NAMESPACE_URL, uuid5

from qdrant_client import QdrantClient, models

from knowledge_pipeline.models import DocumentRecord
from observability import TelemetryCollector

from .embeddings import EmbeddingProvider, build_embedding_provider_from_env
from .models import DocumentSearchHit, QASearchHit


class QdrantKnowledgeStore:
    DOCUMENT_COLLECTION = "knowledge_chunks"
    QA_COLLECTION = "approved_qa"

    def __init__(
        self,
        client: QdrantClient,
        embedding_provider: EmbeddingProvider,
        telemetry: TelemetryCollector | None = None,
    ) -> None:
        self.client = client
        self.embedding_provider = embedding_provider
        self.telemetry = telemetry

    def ensure_collections(self) -> None:
        self._measure("ensure_collections", self._ensure_collections)

    def _ensure_collections(self) -> None:
        for name in (self.DOCUMENT_COLLECTION, self.QA_COLLECTION):
            if not self.client.collection_exists(name):
                self.client.create_collection(
                    collection_name=name,
                    vectors_config=models.VectorParams(
                        size=self.embedding_provider.dimension,
                        distance=models.Distance.COSINE,
                    ),
                )
                if not self._is_local_client():
                    self.client.create_payload_index(
                        collection_name=name,
                        field_name="tenant_id",
                        field_schema=models.PayloadSchemaType.KEYWORD,
                    )

    def index_document(self, tenant_id: str, record: DocumentRecord) -> None:
        if not record.chunks:
            return
        vectors = self.embedding_provider.embed_documents(
            [chunk.text for chunk in record.chunks]
        )
        points = []
        for chunk, vector in zip(record.chunks, vectors):
            points.append(
                models.PointStruct(
                    id=str(uuid5(NAMESPACE_URL, f"chunk:{tenant_id}:{chunk.chunk_id}")),
                    vector=vector,
                    payload={
                        "tenant_id": tenant_id,
                        "chunk_id": chunk.chunk_id,
                        "document_id": record.document_id,
                        "source_name": chunk.source_name,
                        "text": chunk.text,
                        "page_number": chunk.page_number,
                        "metadata": chunk.metadata,
                    },
                )
            )
        self._measure(
            "index_document",
            lambda: self.client.upsert(
                collection_name=self.DOCUMENT_COLLECTION,
                points=points,
                wait=True,
            ),
        )

    def search_documents(
        self,
        tenant_id: str,
        query: str,
        limit: int = 5,
    ) -> list[DocumentSearchHit]:
        points = self._measure(
            "search_documents",
            lambda: self.client.query_points(
                collection_name=self.DOCUMENT_COLLECTION,
                query=self.embedding_provider.embed_query(query),
                query_filter=self._tenant_filter(tenant_id),
                with_payload=True,
                limit=limit,
            ).points,
        )
        return [
            DocumentSearchHit(
                chunk_id=str(point.payload["chunk_id"]),
                document_id=str(point.payload["document_id"]),
                source_name=str(point.payload["source_name"]),
                text=str(point.payload["text"]),
                score=float(point.score),
                page_number=point.payload.get("page_number"),
            )
            for point in points
        ]

    def upsert_approved_qa(
        self,
        qa_id: int,
        tenant_id: str,
        question: str,
        answer: str,
        source_document_id: str | None = None,
    ) -> None:
        self._measure(
            "upsert_approved_qa",
            lambda: self.client.upsert(
                collection_name=self.QA_COLLECTION,
                points=[
                    models.PointStruct(
                        id=str(uuid5(NAMESPACE_URL, f"qa:{tenant_id}:{qa_id}")),
                        vector=self.embedding_provider.embed_query(question),
                        payload={
                            "qa_id": qa_id,
                            "tenant_id": tenant_id,
                            "question": question,
                            "answer": answer,
                            "source_document_id": source_document_id,
                        },
                    )
                ],
                wait=True,
            ),
        )

    def search_qa(
        self,
        tenant_id: str,
        query: str,
        limit: int = 3,
    ) -> list[QASearchHit]:
        points = self._measure(
            "search_qa",
            lambda: self.client.query_points(
                collection_name=self.QA_COLLECTION,
                query=self.embedding_provider.embed_query(query),
                query_filter=self._tenant_filter(tenant_id),
                with_payload=True,
                limit=limit,
            ).points,
        )
        return [
            QASearchHit(
                qa_id=int(point.payload["qa_id"]),
                question=str(point.payload["question"]),
                answer=str(point.payload["answer"]),
                score=float(point.score),
                source_document_id=point.payload.get("source_document_id"),
            )
            for point in points
        ]

    @staticmethod
    def _tenant_filter(tenant_id: str) -> models.Filter:
        return models.Filter(
            must=[
                models.FieldCondition(
                    key="tenant_id",
                    match=models.MatchValue(value=tenant_id),
                )
            ]
        )

    def _is_local_client(self) -> bool:
        implementation = getattr(self.client, "_client", None)
        return implementation is not None and implementation.__class__.__module__.startswith(
            "qdrant_client.local"
        )

    def _measure(self, operation: str, function: Callable[[], "T"]) -> "T":
        started = perf_counter()
        success = True
        span = (
            self.telemetry.span(
                "dependency.qdrant",
                {"dependency.operation": operation},
            )
            if self.telemetry
            else _NullContext()
        )
        try:
            with span:
                return function()
        except Exception:
            success = False
            raise
        finally:
            if self.telemetry:
                self.telemetry.record_dependency(
                    "qdrant",
                    operation,
                    success,
                    int((perf_counter() - started) * 1000),
                )


def build_qdrant_store_from_env(
    telemetry: TelemetryCollector | None = None,
) -> QdrantKnowledgeStore:
    location = os.getenv("QDRANT_URL", ":memory:")
    api_key = os.getenv("QDRANT_API_KEY") or None
    client = (
        QdrantClient(":memory:")
        if location == ":memory:"
        else QdrantClient(url=location, api_key=api_key, timeout=10)
    )
    store = QdrantKnowledgeStore(
        client,
        build_embedding_provider_from_env(telemetry=telemetry),
        telemetry=telemetry,
    )
    store.ensure_collections()
    return store


T = TypeVar("T")


class _NullContext:
    def __enter__(self):
        return None

    def __exit__(self, exc_type, exc_value, traceback):
        return False
