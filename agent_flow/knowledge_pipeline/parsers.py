import csv
import io
import os
import re
from pathlib import Path
from typing import Dict, List, Protocol

import fitz
import pdfplumber
from docx import Document
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph
from PIL import Image

from .models import ParsedBlock, ParsedDocument
from .ocr import OcrEngine, TesseractOcrEngine


class DocumentParser(Protocol):
    document_type: str

    def parse(self, source_name: str, content: bytes) -> ParsedDocument:
        ...


class MarkdownParser:
    document_type = "markdown"

    def parse(self, source_name: str, content: bytes) -> ParsedDocument:
        text = content.decode("utf-8-sig")
        blocks: List[ParsedBlock] = []
        paragraph_lines: List[str] = []

        def flush_paragraph() -> None:
            paragraph = "\n".join(paragraph_lines).strip()
            if paragraph:
                blocks.append(ParsedBlock(kind="paragraph", text=paragraph))
            paragraph_lines.clear()

        for line in text.splitlines():
            heading_match = re.match(r"^(#{1,6})\s+(.+)$", line.strip())
            if heading_match:
                flush_paragraph()
                blocks.append(
                    ParsedBlock(
                        kind="heading",
                        text=heading_match.group(2).strip(),
                        metadata={"level": len(heading_match.group(1))},
                    )
                )
            elif not line.strip():
                flush_paragraph()
            else:
                paragraph_lines.append(line.strip())
        flush_paragraph()
        return ParsedDocument(source_name, self.document_type, blocks)


class CsvParser:
    document_type = "csv"

    def parse(self, source_name: str, content: bytes) -> ParsedDocument:
        rows = list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))
        normalized_rows = [
            [cell.strip() for cell in row]
            for row in rows
            if any(cell.strip() for cell in row)
        ]
        text = "\n".join(" | ".join(row) for row in normalized_rows)
        block = ParsedBlock(
            kind="table",
            text=text,
            metadata={
                "row_count": len(normalized_rows),
                "column_count": max((len(row) for row in normalized_rows), default=0),
            },
        )
        return ParsedDocument(source_name, self.document_type, [block] if text else [])


class DocxParser:
    document_type = "docx"

    def parse(self, source_name: str, content: bytes) -> ParsedDocument:
        document = Document(io.BytesIO(content))
        blocks: List[ParsedBlock] = []
        table_index = 0
        for child in document.element.body.iterchildren():
            if isinstance(child, CT_P):
                paragraph = Paragraph(child, document)
                text = paragraph.text.strip()
                if not text:
                    continue
                style_name = paragraph.style.name if paragraph.style else ""
                kind = "heading" if style_name.lower().startswith("heading") else "paragraph"
                metadata = {"style": style_name} if style_name else {}
                blocks.append(ParsedBlock(kind=kind, text=text, metadata=metadata))
            elif isinstance(child, CT_Tbl):
                table = Table(child, document)
                rows = [
                    [cell.text.strip().replace("\n", " ") for cell in row.cells]
                    for row in table.rows
                ]
                text = "\n".join(" | ".join(row) for row in rows)
                if text.strip():
                    blocks.append(
                        ParsedBlock(
                            kind="table",
                            text=text,
                            metadata={
                                "table_index": table_index,
                                "row_count": len(rows),
                                "column_count": max((len(row) for row in rows), default=0),
                            },
                        )
                    )
                table_index += 1
        return ParsedDocument(source_name, self.document_type, blocks)


class PdfParser:
    document_type = "pdf"

    def __init__(self, ocr_engine: OcrEngine, min_native_chars: int = 20) -> None:
        self.ocr_engine = ocr_engine
        self.min_native_chars = min_native_chars

    def parse(self, source_name: str, content: bytes) -> ParsedDocument:
        blocks: List[ParsedBlock] = []
        used_ocr = False
        rendered_pdf = fitz.open(stream=content, filetype="pdf")
        try:
            with pdfplumber.open(io.BytesIO(content)) as pdf:
                for page_index, page in enumerate(pdf.pages):
                    page_number = page_index + 1
                    native_text = (page.extract_text() or "").strip()
                    text = native_text
                    used_page_ocr = len(native_text) < self.min_native_chars
                    if used_page_ocr:
                        fitz_page = rendered_pdf.load_page(page_index)
                        pixmap = fitz_page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                        image = Image.open(io.BytesIO(pixmap.tobytes("png")))
                        text = self.ocr_engine.extract_text(image).strip()
                        used_ocr = True
                    if text:
                        blocks.append(
                            ParsedBlock(
                                kind="paragraph",
                                text=text,
                                page_number=page_number,
                                metadata={"extraction": "ocr" if used_page_ocr else "native"},
                            )
                        )
                    for table_index, table in enumerate(page.extract_tables() or []):
                        rows = [
                            [(cell or "").strip().replace("\n", " ") for cell in row]
                            for row in table
                        ]
                        table_text = "\n".join(" | ".join(row) for row in rows)
                        if table_text.strip():
                            blocks.append(
                                ParsedBlock(
                                    kind="table",
                                    text=table_text,
                                    page_number=page_number,
                                    metadata={
                                        "table_index": table_index,
                                        "row_count": len(rows),
                                    },
                                )
                            )
        finally:
            rendered_pdf.close()
        return ParsedDocument(source_name, self.document_type, blocks, used_ocr)


class ParserRegistry:
    def __init__(self, parsers: Dict[str, DocumentParser]) -> None:
        self.parsers = parsers

    @classmethod
    def default(cls, ocr_engine: OcrEngine | None = None) -> "ParserRegistry":
        resolved_ocr = ocr_engine or TesseractOcrEngine(
            languages=os.getenv("OCR_LANGUAGES", "chi_sim+eng")
        )
        markdown = MarkdownParser()
        return cls(
            {
                ".md": markdown,
                ".txt": markdown,
                ".csv": CsvParser(),
                ".docx": DocxParser(),
                ".pdf": PdfParser(resolved_ocr),
            }
        )

    @property
    def supported_extensions(self) -> set[str]:
        return set(self.parsers)

    def parse_bytes(self, source_name: str, content: bytes) -> ParsedDocument:
        extension = Path(source_name).suffix.lower()
        parser = self.parsers.get(extension)
        if parser is None:
            raise ValueError(f"Unsupported document extension: {extension}")
        return parser.parse(Path(source_name).name, content)
