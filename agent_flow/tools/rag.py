from rag import RagService

from .base import ToolResult


class RagSearchTool:
    name = "rag_search"
    description = "Searches approved QA cache and the tenant-scoped vector knowledge base."

    def __init__(self, rag_service: RagService, tenant_id: str = "default") -> None:
        self.rag_service = rag_service
        self.tenant_id = tenant_id

    def run(self, input_text: str) -> ToolResult:
        result = self.rag_service.answer(input_text, tenant_id=self.tenant_id)
        if result.mode == "miss":
            return ToolResult(
                tool_name=self.name,
                success=False,
                output="",
                error="No approved QA or document chunk matched.",
                metadata={"mode": result.mode, "tenant_id": self.tenant_id},
            )
        return ToolResult(
            tool_name=self.name,
            success=True,
            output=result.answer,
            metadata={
                "mode": result.mode,
                "tenant_id": self.tenant_id,
                "qa_id": result.qa_id,
                "sources": [
                    {
                        "document_id": source.document_id,
                        "chunk_id": source.chunk_id,
                        "source_name": source.source_name,
                        "page_number": source.page_number,
                        "score": source.score,
                    }
                    for source in result.sources
                ],
            },
        )
