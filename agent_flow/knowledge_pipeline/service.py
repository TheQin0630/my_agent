from pathlib import Path
from threading import RLock
from typing import Dict, List, Optional, Protocol

from .chunking import DocumentChunker
from .models import DocumentRecord
from .parsers import ParserRegistry
from .storage import DocumentValidationError, LocalDocumentStorage


class DocumentIngestionService:
    def __init__(
        self,
        parser_registry: ParserRegistry,
        storage: LocalDocumentStorage,
        chunker: Optional[DocumentChunker] = None,
        document_indexer: Optional["DocumentIndexer"] = None,
    ) -> None:
        self.parser_registry = parser_registry
        self.storage = storage
        self.chunker = chunker or DocumentChunker()
        self.document_indexer = document_indexer
        self._records: Dict[str, DocumentRecord] = {}
        self._lock = RLock()

    def ingest(
        self,
        filename: str,
        content: bytes,
        tenant_id: str = "default",
    ) -> DocumentRecord:
        safe_name = self.storage.validate(filename, content)
        document_id = self.storage.new_document_id()
        storage_path = self.storage.save(document_id, safe_name, content)
        try:
            parsed = self.parser_registry.parse_bytes(safe_name, content)
            chunks = self.chunker.split(parsed)
        except Exception as exc:
            self.storage.delete(storage_path)
            if isinstance(exc, DocumentValidationError):
                raise
            raise DocumentValidationError("文档内容无法解析。") from exc
        record = DocumentRecord(
            document_id=document_id,
            filename=safe_name,
            status="PROCESSED",
            document_type=parsed.document_type,
            storage_path=str(storage_path),
            chunk_count=len(chunks),
            used_ocr=parsed.used_ocr,
            chunks=chunks,
        )
        try:
            if self.document_indexer:
                self.document_indexer.index_document(tenant_id, record)
        except Exception as exc:
            self.storage.delete(storage_path)
            raise DocumentValidationError("文档索引失败，请稍后重试。") from exc
        with self._lock:
            self._records[document_id] = record
        return record

    def get(self, document_id: str) -> Optional[DocumentRecord]:
        with self._lock:
            return self._records.get(document_id)

    def list_documents(self, limit: int = 50) -> List[DocumentRecord]:
        if limit < 1 or limit > 100:
            raise ValueError("limit must be between 1 and 100")
        with self._lock:
            return list(reversed(self._records.values()))[:limit]


class DocumentIndexer(Protocol):
    def index_document(self, tenant_id: str, record: DocumentRecord) -> None:
        ...


def build_default_knowledge_service(
    document_indexer: Optional[DocumentIndexer] = None,
) -> DocumentIngestionService:
    return DocumentIngestionService(
        parser_registry=ParserRegistry.default(),
        storage=LocalDocumentStorage(Path("data/uploads")),
        document_indexer=document_indexer,
    )
