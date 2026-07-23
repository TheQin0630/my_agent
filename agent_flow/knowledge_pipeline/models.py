from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class ParsedBlock:
    kind: str
    text: str
    page_number: Optional[int] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ParsedDocument:
    source_name: str
    document_type: str
    blocks: List[ParsedBlock]
    used_ocr: bool = False


@dataclass(frozen=True)
class DocumentChunk:
    chunk_id: str
    source_name: str
    text: str
    page_number: Optional[int]
    metadata: Dict[str, Any]


@dataclass(frozen=True)
class DocumentRecord:
    document_id: str
    filename: str
    status: str
    document_type: str
    storage_path: str
    chunk_count: int
    used_ocr: bool
    chunks: List[DocumentChunk] = field(repr=False)
