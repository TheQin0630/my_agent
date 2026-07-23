import io
import sys
import tempfile
import unittest
from pathlib import Path

import fitz
from docx import Document
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont


PROJECT_DIR = Path(__file__).resolve().parents[1] / "agent_flow"
sys.path.insert(0, str(PROJECT_DIR))

from api import create_app
from knowledge_pipeline import (
    DocumentChunker,
    DocumentIngestionService,
    DocumentValidationError,
    LocalDocumentStorage,
    ParserRegistry,
    TesseractOcrEngine,
)


class FakeOcrEngine:
    def __init__(self):
        self.call_count = 0

    def extract_text(self, image):
        self.call_count += 1
        return "OCR 扫描页文本"


class KnowledgePipelineTest(unittest.TestCase):
    def setUp(self):
        self.ocr = FakeOcrEngine()
        self.registry = ParserRegistry.default(ocr_engine=self.ocr)

    def test_markdown_parser_preserves_heading_and_paragraph_blocks(self):
        result = self.registry.parse_bytes(
            "guide.md",
            "# 安装指南\n\n请先安装 Python 3.11。".encode("utf-8"),
        )

        self.assertEqual("markdown", result.document_type)
        self.assertEqual("heading", result.blocks[0].kind)
        self.assertIn("安装指南", result.blocks[0].text)
        self.assertEqual("paragraph", result.blocks[1].kind)

    def test_csv_parser_preserves_table_rows_and_columns(self):
        result = self.registry.parse_bytes(
            "pricing.csv",
            "产品,价格\n基础版,99\n企业版,299".encode("utf-8"),
        )

        table = result.blocks[0]
        self.assertEqual("table", table.kind)
        self.assertIn("产品 | 价格", table.text)
        self.assertEqual(3, table.metadata["row_count"])

    def test_docx_parser_extracts_paragraphs_and_tables(self):
        document = Document()
        document.add_heading("退款政策", level=1)
        document.add_paragraph("签收后七天内可以申请。")
        table = document.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "状态"
        table.cell(0, 1).text = "时效"
        table.cell(1, 0).text = "已支付"
        table.cell(1, 1).text = "即时"
        stream = io.BytesIO()
        document.save(stream)

        result = self.registry.parse_bytes("policy.docx", stream.getvalue())

        self.assertIn("退款政策", " ".join(item.text for item in result.blocks))
        table_blocks = [item for item in result.blocks if item.kind == "table"]
        self.assertEqual(1, len(table_blocks))
        self.assertIn("状态 | 时效", table_blocks[0].text)

    def test_docx_parser_preserves_paragraph_and_table_order(self):
        document = Document()
        document.add_paragraph("表格之前")
        table = document.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "字段"
        table.cell(0, 1).text = "取值"
        document.add_paragraph("表格之后")
        stream = io.BytesIO()
        document.save(stream)

        result = self.registry.parse_bytes("ordered.docx", stream.getvalue())

        self.assertEqual(
            ["表格之前", "字段 | 取值", "表格之后"],
            [block.text for block in result.blocks],
        )

    def test_scanned_pdf_page_uses_ocr_when_no_native_text_exists(self):
        pdf = fitz.open()
        page = pdf.new_page(width=300, height=200)
        image = Image.new("RGB", (300, 200), "white")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        page.insert_image(page.rect, stream=buffer.getvalue())
        pdf_bytes = pdf.tobytes()
        pdf.close()

        result = self.registry.parse_bytes("scan.pdf", pdf_bytes)

        self.assertEqual(1, self.ocr.call_count)
        self.assertTrue(result.used_ocr)
        self.assertIn("OCR 扫描页文本", result.blocks[0].text)
        self.assertEqual(1, result.blocks[0].page_number)

    def test_pdf_parser_extracts_ruled_table_as_structured_block(self):
        pdf = fitz.open()
        page = pdf.new_page(width=400, height=240)
        x_positions = [40, 200, 360]
        y_positions = [40, 100, 160]
        for x in x_positions:
            page.draw_line((x, y_positions[0]), (x, y_positions[-1]))
        for y in y_positions:
            page.draw_line((x_positions[0], y), (x_positions[-1], y))
        page.insert_text((60, 76), "Product", fontsize=16)
        page.insert_text((220, 76), "Price", fontsize=16)
        page.insert_text((60, 136), "Enterprise", fontsize=16)
        page.insert_text((220, 136), "299", fontsize=16)
        pdf_bytes = pdf.tobytes()
        pdf.close()

        result = self.registry.parse_bytes("pricing.pdf", pdf_bytes)

        table_blocks = [block for block in result.blocks if block.kind == "table"]
        self.assertEqual(1, len(table_blocks))
        self.assertIn("Product | Price", table_blocks[0].text)
        self.assertIn("Enterprise | 299", table_blocks[0].text)

    def test_chunker_keeps_page_and_block_source_metadata(self):
        parsed = self.registry.parse_bytes(
            "guide.md",
            ("# 配置\n\n" + "配置内容。" * 80).encode("utf-8"),
        )
        chunks = DocumentChunker(max_chars=120, overlap_chars=20).split(parsed)

        self.assertGreater(len(chunks), 1)
        self.assertEqual("guide.md", chunks[0].source_name)
        self.assertIn("block_indexes", chunks[0].metadata)
        self.assertLessEqual(len(chunks[0].text), 120)

    def test_chunker_repeats_table_header_when_table_is_split(self):
        csv_content = "列A,列B\n" + "\n".join(
            f"第{index}行,这是较长的内容{index}" for index in range(20)
        )
        parsed = self.registry.parse_bytes("large.csv", csv_content.encode("utf-8"))

        chunks = DocumentChunker(max_chars=100, overlap_chars=10).split(parsed)

        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(chunk.text.startswith("列A | 列B") for chunk in chunks))
        self.assertTrue(all(len(chunk.text) <= 100 for chunk in chunks))

    def test_chunker_does_not_drop_oversized_table_row_content(self):
        long_value = "关键内容" * 60
        parsed = self.registry.parse_bytes(
            "large-row.csv",
            f"名称,说明\n企业版,{long_value}".encode("utf-8"),
        )

        chunks = DocumentChunker(max_chars=100, overlap_chars=10).split(parsed)

        joined_payload = "".join(
            chunk.text.split("\n", 1)[1]
            for chunk in chunks
            if "\n" in chunk.text
        )
        self.assertIn(long_value, joined_payload.replace("企业版 | ", "", 1))

    def test_ingestion_rejects_unsupported_or_oversized_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            service = DocumentIngestionService(
                parser_registry=self.registry,
                storage=LocalDocumentStorage(Path(temp_dir), max_bytes=10),
            )
            with self.assertRaises(DocumentValidationError):
                service.ingest("malware.exe", b"bad")
            with self.assertRaises(DocumentValidationError):
                service.ingest("too-large.md", b"x" * 11)

    def test_ingestion_sanitizes_filename_and_returns_chunks(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            service = DocumentIngestionService(
                parser_registry=self.registry,
                storage=LocalDocumentStorage(Path(temp_dir)),
            )

            record = service.ingest("../guide.md", "# 指南\n内容".encode("utf-8"))

            self.assertEqual("guide.md", record.filename)
            self.assertEqual("PROCESSED", record.status)
            self.assertGreater(record.chunk_count, 0)
            self.assertTrue(Path(record.storage_path).is_file())

    def test_ingestion_removes_saved_file_when_document_is_malformed(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            service = DocumentIngestionService(
                parser_registry=self.registry,
                storage=LocalDocumentStorage(Path(temp_dir)),
            )

            with self.assertRaises(DocumentValidationError):
                service.ingest("broken.docx", b"PK-not-a-valid-zip")

            self.assertEqual([], list(Path(temp_dir).glob("*")))


class TesseractIntegrationTest(unittest.TestCase):
    def test_tesseract_reports_unavailable_when_language_data_is_missing(self):
        engine = TesseractOcrEngine(languages="definitely_missing_language")

        self.assertFalse(engine.is_available())

    def test_tesseract_extracts_text_from_rendered_page(self):
        engine = TesseractOcrEngine(languages="eng")
        self.assertTrue(engine.is_available())
        image = Image.new("RGB", (1200, 320), "white")
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 88)
        draw.text((40, 90), "INVOICE TOTAL 12345", fill="black", font=font)

        text = engine.extract_text(image)

        self.assertIn("INVOICE", text.upper())
        self.assertIn("12345", text)

    def test_tesseract_extracts_simplified_chinese(self):
        engine = TesseractOcrEngine()
        self.assertTrue(engine.is_available())
        image = Image.new("RGB", (1800, 500), "white")
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype("C:/Windows/Fonts/simsun.ttc", 120)
        draw.text(
            (80, 130),
            "退款政策 七天内申请",
            fill="black",
            font=font,
            stroke_width=1,
        )

        text = engine.extract_text(image).replace(" ", "")

        self.assertIn("退款政策", text)
        self.assertIn("七天内申请", text)


class KnowledgeUploadAPITest(unittest.TestCase):
    def test_upload_document_returns_processed_record(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            service = DocumentIngestionService(
                parser_registry=ParserRegistry.default(ocr_engine=FakeOcrEngine()),
                storage=LocalDocumentStorage(Path(temp_dir)),
            )
            client = TestClient(create_app(knowledge_service=service))

            response = client.post(
                "/api/v1/knowledge/documents",
                files={
                    "file": (
                        "guide.md",
                        "# 安装指南\n请安装 Python。".encode("utf-8"),
                        "text/markdown",
                    )
                },
            )

            self.assertEqual(201, response.status_code)
            data = response.json()
            self.assertEqual("PROCESSED", data["status"])
            self.assertEqual("guide.md", data["filename"])
            self.assertGreater(data["chunk_count"], 0)

            detail = client.get(f"/api/v1/knowledge/documents/{data['document_id']}")
            self.assertEqual(200, detail.status_code)
            self.assertEqual(data["document_id"], detail.json()["document_id"])
            listing = client.get("/api/v1/knowledge/documents")
            self.assertEqual(200, listing.status_code)
            self.assertEqual(data["document_id"], listing.json()[0]["document_id"])

    def test_get_unknown_document_returns_404(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            service = DocumentIngestionService(
                parser_registry=ParserRegistry.default(ocr_engine=FakeOcrEngine()),
                storage=LocalDocumentStorage(Path(temp_dir)),
            )
            client = TestClient(create_app(knowledge_service=service))

            response = client.get("/api/v1/knowledge/documents/DOC-NOT-FOUND")

            self.assertEqual(404, response.status_code)
            self.assertEqual("DOCUMENT_NOT_FOUND", response.json()["code"])


if __name__ == "__main__":
    unittest.main()
