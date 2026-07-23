from typing import List
from uuid import uuid4

from .models import DocumentChunk, ParsedDocument


class DocumentChunker:
    def __init__(self, max_chars: int = 800, overlap_chars: int = 120) -> None:
        if max_chars < 50:
            raise ValueError("max_chars must be at least 50")
        if overlap_chars < 0 or overlap_chars >= max_chars:
            raise ValueError("overlap_chars must be between 0 and max_chars")
        self.max_chars = max_chars
        self.overlap_chars = overlap_chars

    def split(self, document: ParsedDocument) -> List[DocumentChunk]:
        chunks: List[DocumentChunk] = []
        for block_index, block in enumerate(document.blocks):
            text = block.text.strip()
            if not text:
                continue
            pieces = (
                self._split_table(text)
                if block.kind == "table"
                else self._split_prose(text)
            )
            for piece in pieces:
                if piece:
                    chunks.append(
                        DocumentChunk(
                            chunk_id=f"CHK-{uuid4().hex[:16]}",
                            source_name=document.source_name,
                            text=piece,
                            page_number=block.page_number,
                            metadata={
                                "block_indexes": [block_index],
                                "block_kind": block.kind,
                                **block.metadata,
                            },
                        )
                    )
        return chunks

    def _split_table(self, text: str) -> List[str]:
        rows = [row.strip() for row in text.splitlines() if row.strip()]
        if not rows:
            return []
        header = rows[0]
        if len(text) <= self.max_chars:
            return [text]
        if len(header) >= self.max_chars:
            return self._split_prose(text)
        pieces: List[str] = []
        current = header
        for row in rows[1:]:
            candidate = f"{current}\n{row}"
            if len(candidate) <= self.max_chars:
                current = candidate
                continue
            available = self.max_chars - len(header) - 1
            if current != header:
                pieces.append(current)
                current = header
            if len(row) <= available:
                current = f"{header}\n{row}"
            else:
                for offset in range(0, len(row), available):
                    pieces.append(f"{header}\n{row[offset:offset + available]}")
        if current != header:
            pieces.append(current)
        return pieces

    def _split_prose(self, text: str) -> List[str]:
        pieces: List[str] = []
        start = 0
        boundaries = "\n。！？；.!?;"
        while start < len(text):
            hard_end = min(start + self.max_chars, len(text))
            end = hard_end
            if hard_end < len(text):
                search_from = start + max(1, self.max_chars // 2)
                boundary = max(text.rfind(mark, search_from, hard_end) for mark in boundaries)
                if boundary >= search_from:
                    end = boundary + 1
            piece = text[start:end].strip()
            if piece:
                pieces.append(piece)
            if end >= len(text):
                break
            start = max(start + 1, end - self.overlap_chars)
        return pieces
